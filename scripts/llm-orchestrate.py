"""Generate Skill graphs with a metered LLM, then execute them through the platform proxy.

The model never sees answer workbooks. Run with --plan before --execute.
"""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
FLOW_ID = "@com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN"
VALIDATORS = ("validate-input", "validate-output")
MODEL = "deepseek/deepseek-flash"
API_BASE = "https://uniapi.thingo.com.cn/v1"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def http_json(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=180) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError("HTTP {} from {}".format(error.code, url)) from error
    except URLError as error:
        raise RuntimeError("Could not reach {}: {}".format(url, error.reason)) from error


def credentials(env_file):
    values = {}
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip().isidentifier():
                values[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("THINGO_UNI_API_KEY", "RESEARCH_PROJECT_ID", "RESEARCH_USER_ID"):
        values[key] = os.environ.get(key) or values.get(key)
        if not values[key]:
            raise RuntimeError("Missing {} in environment or {}".format(key, env_file))
    return values


def safe_error(error, secret):
    message = "{}: {}".format(type(error).__name__, error)
    return message.replace(secret["THINGO_UNI_API_KEY"], "[REDACTED]")[:500]


def operation_catalog(tasks):
    # The public task catalog doubles as the current atomic Skill contract.
    catalog = [{"id": task["skill"], "capability": task["category"]} for task in tasks]
    catalog.append({"id": "text-date-only", "capability": "检查日期边界是否为文本单元格；不是日期筛选操作"})
    return catalog


def prompt(task, operations, mode):
    instruction = (
        "Choose an ordered chain of exactly three atomic Skills for this spreadsheet task. "
        "Return only JSON: {\"order\":[\"id\",\"id\",\"id\"],\"reason\":\"short explanation\"}. "
        "Use each validator once and choose exactly one operation from the catalog. "
        "Do not invent Skills. A separate executor will validate and run the graph."
    )
    task_input = {"task_id": task["id"], "type": task["type"], "problem": task["problem"]}
    context = {"task": task_input, "validators": list(VALIDATORS), "operations": operations}
    if mode == "guided":
        context["human_structure"] = {
            "locked_first": "validate-input",
            "locked_last": "validate-output",
            "middle_slot": "Choose one operation yourself; the previous manual graph fixed only the validation order.",
            "reason": "The previous manual graph passed three examples with this dependency direction.",
        }
        if task["id"] == "17-35":
            context["human_structure"]["excluded_candidate"] = "text-date-only"
        instruction += " Respect human_structure; explain your selected operation."
    return [
        {"role": "system", "content": instruction},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]


def parse_decision(content, operations):
    raw = content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    decision = json.loads(raw)
    order = decision.get("order")
    allowed = set(VALIDATORS) | {entry["id"] for entry in operations}
    if (not isinstance(order, list) or len(order) != 3 or
            any(not isinstance(item, str) or item not in allowed for item in order) or
            len(set(order)) != 3 or sum(item not in VALIDATORS for item in order) != 1 or
            set(VALIDATORS) - set(order)):
        raise ValueError("Model returned an invalid three-node Skill chain")
    reason = decision.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Model omitted its selection reason")
    return {"order": order, "reason": reason.strip()[:1000]}


def graph_outline(view):
    return {"id": view["id"],
            "elements": [{"id": element["id"],
                          "skillId": element["pendant"]["data"]["detail"]["skillId"]}
                         for element in view["elements"]],
            "links": [{"fromElementId": link["fromElementId"],
                       "toElementId": link["toElementId"]} for link in view["links"]]}


def evolution_prompt(task, operations, example, failed_graph, failed_step, previous_attempt=None):
    instruction = (
        "Generate a new executable Skill graph as one JSON object with id, elements, links, reason. "
        "Each element has id and skillId; each link has fromElementId and toElementId. "
        "Use exactly three distinct nodes in a connected directed chain: validate-input first, "
        "one operation from the catalog second, validate-output last. "
        "The failed text-date-only node is excluded. Match the example's graph schema, "
        "but choose the operation for the target task yourself. Return only JSON."
    )
    context = {"task": {"id": task["id"], "type": task["type"], "problem": task["problem"]},
               "target_graph_id": "spreadsheetbench-" + task["id"],
               "example_graph": example, "failed_graph": failed_graph,
               "execution_feedback": {"failed_skill": failed_step["skill"],
                                      "reason": failed_step["reason"]},
               "available_operations": operations,
               "human_constraints": {"locked_first": "validate-input",
                                     "locked_last": "validate-output",
                                     "excluded_skill": "text-date-only"}}
    if previous_attempt:
        context["revision_feedback"] = {"previous_order": previous_attempt.get("order"),
                                        "error": previous_attempt.get("error"),
                                        "status": previous_attempt["status"]}
    return [{"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]


def parse_generated_graph(content, operations, task_id):
    raw = content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    graph = json.loads(raw)
    if not isinstance(graph, dict) or graph.get("id") != "spreadsheetbench-" + task_id:
        raise ValueError("Model graph has an incorrect task id")
    elements, links = graph.get("elements"), graph.get("links")
    if not isinstance(elements, list) or len(elements) != 3 or not isinstance(links, list) or len(links) != 2:
        raise ValueError("Model graph must have three elements and two links")
    nodes = {}
    allowed = set(VALIDATORS) | {operation["id"] for operation in operations}
    for element in elements:
        if not isinstance(element, dict):
            raise ValueError("Invalid model graph element")
        node_id, skill_id = element.get("id"), element.get("skillId")
        if (not isinstance(node_id, str) or not node_id or node_id in nodes or
                not isinstance(skill_id, str) or skill_id not in allowed):
            raise ValueError("Unknown or duplicate model Skill node")
        nodes[node_id] = skill_id
    outgoing, targets = {}, set()
    for link in links:
        if not isinstance(link, dict):
            raise ValueError("Invalid model graph link")
        source, target = link.get("fromElementId"), link.get("toElementId")
        if source not in nodes or target not in nodes or source == target or source in outgoing or target in targets:
            raise ValueError("Invalid model graph dependency")
        outgoing[source] = target
        targets.add(target)
    roots = [node_id for node_id in nodes if node_id not in targets]
    if len(roots) != 1:
        raise ValueError("Model graph needs one root")
    order, seen, current = [], set(), roots[0]
    while current and current not in seen:
        seen.add(current)
        order.append(nodes[current])
        current = outgoing.get(current)
    if len(order) != 3 or order[0] != "validate-input" or order[-1] != "validate-output" or \
            order[1] in VALIDATORS or order[1] == "text-date-only":
        raise ValueError("Model graph violates the human graph constraints")
    reason = graph.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Model graph needs a reason")
    clean_elements = [{"id": element["id"], "skillId": element["skillId"]} for element in elements]
    clean_links = [{"fromElementId": link["fromElementId"], "toElementId": link["toElementId"]}
                   for link in links]
    return {"id": graph["id"], "elements": clean_elements, "links": clean_links,
            "reason": reason.strip()[:1000]}, order


def skill_order(view):
    return [node["pendant"]["data"]["detail"]["skillId"] for node in view["elements"]]


def build_view(template, order, labels):
    view = copy.deepcopy(template)
    templates = dict(zip(skill_order(template), template["elements"]))
    operation_template = next(node for node in template["elements"]
                              if node["id"] not in VALIDATORS)
    elements = []
    for index, skill_id in enumerate(order):
        node = copy.deepcopy(templates.get(skill_id, operation_template))
        node["id"] = skill_id
        node["name"] = labels[skill_id]
        node["x"] = 120 + index * 240
        detail = node["pendant"]["data"]["detail"]
        detail["id"] = detail["skillId"] = skill_id
        detail["model"]["id"] = detail["model"]["name"] = skill_id
        detail["model"]["modelTitle"] = labels[skill_id]
        detail["component"]["id"] = detail["component"]["modelId"] = skill_id
        detail["component"]["x"] = node["x"]
        elements.append(node)
    view["elements"] = elements
    links = []
    for index in range(len(order) - 1):
        link = copy.deepcopy(template["links"][0])
        link["id"] = "link-{}".format(index)
        link["fromElementId"] = order[index]
        link["toElementId"] = order[index + 1]
        link["points"] = [{"x": 270 + index * 240, "y": 270},
                          {"x": 360 + index * 240, "y": 270}]
        links.append(link)
    view["links"] = links
    return view


def run_graph(base_url, view):
    response = http_json(base_url + "/skillTesting-core/api/engine/flow",
                         {"flowId": FLOW_ID, "params": {"structure": json.dumps(view, ensure_ascii=False)}})
    result = response.get("data", {}).get("value", {}).get("result")
    if not result:
        raise RuntimeError("FLOW_RUN rejected the proposed graph: {}".format(response.get("message", "no result")))
    return json.loads(result)


def evolve_case(base_url, args, tasks, operations, labels, secret):
    """Revise an observed failed candidate and keep a new graph only if its score improves."""
    from research_llm import completion

    task = next(task for task in tasks if task["case_number"] == 7)
    template = http_json(base_url + "/cases/case7.json")
    example = graph_outline(http_json(base_url + "/cases/case9.json"))
    seed_order = ["validate-input", "text-date-only", "filter-date-rows", "validate-output"]
    seed = build_view(template, seed_order, labels)
    initial = run_graph(base_url, seed)
    write_json(args.output / "seed-report.json", initial)
    initial_passes = sum(bool(case["after"] and case["after"]["passed"]) for case in initial["cases"])
    if initial_passes != 0:
        raise RuntimeError("Expected the observed text-date-only candidate to fail all three inputs")
    failed = next((step for step in initial["cases"][0]["steps"] if step["status"] == "failed"), None)
    if not failed or failed["skill"] != "text-date-only":
        raise RuntimeError("Initial failure no longer matches the prior feedback")

    history = []
    summary = {"case": 7, "task": task["id"], "model": args.model,
               "example_case": 9, "example_task": "22-47",
               "seed_order": seed_order, "seed_passed": initial_passes,
               "seed_failed_skill": failed["skill"], "seed_failure": failed["reason"],
               "attempts": [], "accepted": False, "rollback": False}
    original_hashes = [case["input_sha256"] for case in initial["cases"]]
    for revision in range(1, args.revisions + 1):
        messages = evolution_prompt(task, operations, example, graph_outline(seed), failed,
                                    history[-1] if history else None)
        attempt = {"revision": revision,
                   "prompt_sha256": hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest(),
                   "status": "invalid_model_structure"}
        try:
            response = completion(model=args.model, messages=messages, api_key=secret["THINGO_UNI_API_KEY"],
                                  api_base=API_BASE, temperature=0, max_tokens=400, timeout=60)
            content = response.choices[0].message.content
            attempt["model_response_id"] = getattr(response, "id", None)
            write_json(args.output / "raw" / "revision-{}.json".format(revision), {"content": content})
            model_graph, order = parse_generated_graph(content, operations, task["id"])
            attempt.update({"order": order, "reason": model_graph["reason"], "model_graph": model_graph})
            view = build_view(template, order, labels)
            report = run_graph(base_url, view)
            write_json(args.output / "revision-{}-report.json".format(revision), report)
            if [case["input_sha256"] for case in report["cases"]] != original_hashes:
                raise RuntimeError("Input workbooks changed between candidate and revision")
            passes = sum(bool(case["after"] and case["after"]["passed"]) for case in report["cases"])
            attempt["after_passed"] = passes
            attempt["status"] = "passed" if passes == 3 else "scored_failed"
            if passes > initial_passes and report["passed"]:
                summary["accepted"] = True
                summary["final_order"] = order
                summary["final_passed"] = passes
                write_json(args.output / "accepted-view.json", view)
                summary["attempts"].append(attempt)
                break
            failed = next((step for case in report["cases"] for step in case["steps"]
                           if step["status"] == "failed"), None) or {
                               "skill": order[1], "reason": "Output did not pass all three input cases"}
        except Exception as error:
            attempt["error"] = safe_error(error, secret)
        history.append(attempt)
        summary["attempts"].append(attempt)
        write_json(args.output / "summary.json", summary)
    if not summary["accepted"]:
        summary["rollback"] = True
        summary["final_order"] = skill_order(template)
        rollback_report = run_graph(base_url, template)
        write_json(args.output / "rollback-report.json", rollback_report)
        summary["final_passed"] = sum(bool(case["after"] and case["after"]["passed"])
                                      for case in rollback_report["cases"])
    write_json(args.output / "summary.json", summary)
    print("case7 revisions: {} accepted={} rollback={}".format(len(summary["attempts"]),
          summary["accepted"], summary["rollback"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--plan", action="store_true", help="Show fixed calls without contacting the model or services")
    action.add_argument("--execute", action="store_true", help="Call the model and execute through the frontend proxy")
    action.add_argument("--replay", action="store_true", help="Re-run published guided views without a model key")
    action.add_argument("--evolve-plan", action="store_true", help="Show the bounded failure-feedback revision plan")
    action.add_argument("--evolve", action="store_true", help="Revise the observed case7 failure with a metered LLM")
    parser.add_argument("--mode", choices=("baseline", "guided", "both"), default="both")
    parser.add_argument("--cases", help="Comma-separated case numbers for a small preflight, for example 1,7")
    parser.add_argument("--base-url", default="http://localhost:3000")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--env-file", type=Path, default=ROOT.parent / "research" / ".env")
    parser.add_argument("--ledger", type=Path, default=ROOT.parent / "research" / "logs" / "model-usage.sqlite3")
    parser.add_argument("--output", type=Path, default=ROOT / "local-results" / "llm")
    parser.add_argument("--frontend", type=Path, default=ROOT.parent / "rsi-data-platform")
    parser.add_argument("--publish-views", action="store_true", help="Copy successful guided graphs to frontend public/generated")
    parser.add_argument("--revisions", type=int, default=2, help="Maximum LLM revisions after the observed failure")
    args = parser.parse_args()
    if not 1 <= args.revisions <= 3:
        parser.error("--revisions must be between 1 and 3")
    tasks = read_json(ROOT / "bench" / "tasks.json")
    if len(tasks) != 10 or len({task["id"] for task in tasks}) != 10:
        raise RuntimeError("Expected exactly ten distinct tasks")
    all_tasks = tasks
    if args.cases:
        selected = {int(value.strip()) for value in args.cases.split(",")}
        tasks = [task for task in tasks if task["case_number"] in selected]
        if len(tasks) != len(selected):
            raise RuntimeError("--cases must contain distinct numbers from 1 through 10")
        if args.publish_views:
            parser.error("--publish-views requires all ten cases")
    operations = operation_catalog(all_tasks)
    labels = {"validate-input": "输入检查", "validate-output": "结果检查"}
    labels.update({entry["id"]: entry["capability"] for entry in operations})
    modes = ("baseline", "guided") if args.mode == "both" else (args.mode,)
    plan = [{"case": task["case_number"], "task": task["id"], "mode": mode}
            for task in tasks for mode in modes]
    if args.plan:
        print(json.dumps({"model": args.model, "calls": len(plan), "plan": plan}, ensure_ascii=False, indent=2))
        return
    if args.evolve_plan:
        print(json.dumps({"case": 7, "task": "17-35", "seed": ["validate-input", "text-date-only",
                          "filter-date-rows", "validate-output"], "model": args.model,
                          "example_case": 9, "model_output": "elements and links JSON",
                          "maximum_model_calls": args.revisions, "feedback": "first failed Skill and reason only",
                          "acceptance": "same input hashes, 3/3 passing cases, and improvement over 0/3"},
                         ensure_ascii=False, indent=2))
        return

    base_url = args.base_url.rstrip("/")
    if args.replay:
        published = read_json(args.frontend / "public" / "generated" / "summary.json")
        if len(published) != 10:
            raise RuntimeError("Expected ten published guided decisions")
        rows = []
        for task in tasks:
            number = task["case_number"]
            decision = next((item for item in published if item["case"] == number), None)
            if not decision or decision["task"] != task["id"]:
                raise RuntimeError("Published decision is missing for case{}".format(number))
            view = http_json(base_url + "/generated/case{}.json".format(number))
            if view.get("id") != "spreadsheetbench-" + task["id"] or skill_order(view) != decision["order"]:
                raise RuntimeError("Published graph and decision differ for case{}".format(number))
            report = run_graph(base_url, view)
            write_json(args.output / "replay" / "case{}.json".format(number), report)
            row = {"case": number, "task": task["id"], "passed": report["passed"],
                   "before_passed": sum(bool(case["before"]["passed"]) for case in report["cases"]),
                   "after_passed": sum(bool(case["after"] and case["after"]["passed"]) for case in report["cases"])}
            rows.append(row)
            print("case{} replay: {}/3".format(number, row["after_passed"]), flush=True)
        write_json(args.output / "replay-summary.json", rows)
        if any(not row["passed"] or row["after_passed"] != 3 for row in rows):
            raise RuntimeError("At least one published guided graph failed replay")
        return

    from research_llm import completion, configure

    secret = credentials(args.env_file)
    configure(project_id=secret["RESEARCH_PROJECT_ID"], user_id=secret["RESEARCH_USER_ID"],
              ledger_path=args.ledger)
    live_tasks = http_json(base_url + "/skillTesting-core/api/bench/tasks").get("tasks")
    if not isinstance(live_tasks, list) or [task["id"] for task in live_tasks] != [task["id"] for task in all_tasks]:
        raise RuntimeError("Frontend proxy task catalog differs from the fixed ten-task dataset")
    if args.evolve:
        evolve_case(base_url, args, all_tasks, operations, labels, secret)
        return
    rows = []
    for task in tasks:
        number = task["case_number"]
        template = http_json(base_url + "/cases/case{}.json".format(number))
        manual_order = skill_order(template)
        if manual_order != ["validate-input", task["skill"], "validate-output"]:
            raise RuntimeError("Frontend case{} differs from the reviewed manual graph".format(number))
        for mode in modes:
            messages = prompt(task, operations, mode)
            row = {"case": number, "task": task["id"], "mode": mode, "model": args.model,
                   "prompt_sha256": hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest(),
                   "manual_order": manual_order, "status": "model_failed"}
            try:
                response = completion(model=args.model, messages=messages, api_key=secret["THINGO_UNI_API_KEY"],
                                      api_base=API_BASE, temperature=0, max_tokens=250, timeout=60)
                content = response.choices[0].message.content
                if not isinstance(content, str):
                    raise ValueError("Model returned no text")
                # Full model response stays in ignored local-results for debugging.
                write_json(args.output / "raw" / "{}-{}.json".format(mode, number), {"content": content})
                row["model_response_id"] = getattr(response, "id", None)
                row["status"] = "invalid_model_structure"
                decision = parse_decision(content, operations)
                row.update(decision)
                if mode == "guided" and (decision["order"][0] != "validate-input" or
                                         decision["order"][-1] != "validate-output"):
                    raise ValueError("Model violated the locked human structure")
                if mode == "guided" and task["id"] == "17-35" and "text-date-only" in decision["order"]:
                    raise ValueError("Model selected the candidate excluded by prior failure feedback")
                view = build_view(template, decision["order"], labels)
                write_json(args.output / "views" / "{}-case{}.json".format(mode, number), view)
                row["status"] = "execution_failed"
                report = run_graph(base_url, view)
                write_json(args.output / "reports" / "{}-case{}.json".format(mode, number), report)
                row["before_passed"] = sum(bool(case["before"]["passed"]) for case in report["cases"])
                row["after_passed"] = sum(bool(case["after"] and case["after"]["passed"]) for case in report["cases"])
                row["status"] = "passed" if report["passed"] else "scored_failed"
            except Exception as error:
                row["error"] = safe_error(error, secret)
            rows.append(row)
            write_json(args.output / "summary.json", rows)
            print("case{} {}: {}".format(number, mode, row["status"]), flush=True)
    if args.publish_views:
        guided = [row for row in rows if row["mode"] == "guided"]
        if len(guided) != 10 or any(row["status"] != "passed" for row in guided):
            raise RuntimeError("All ten guided graphs must pass before publishing frontend views")
        public = args.frontend / "public" / "generated"
        for row in guided:
            number = row["case"]
            source = args.output / "views" / "guided-case{}.json".format(number)
            write_json(public / "case{}.json".format(number), read_json(source))
        write_json(public / "summary.json", [{key: row[key] for key in
                    ("case", "task", "model", "order", "reason", "prompt_sha256", "status")}
                    for row in guided])
    print("Saved {} actual decisions to {}".format(len(rows), args.output))


if __name__ == "__main__":
    main()

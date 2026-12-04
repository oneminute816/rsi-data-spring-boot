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
    for index in range(2):
        link = copy.deepcopy(template["links"][index])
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--plan", action="store_true", help="Show fixed calls without contacting the model or services")
    action.add_argument("--execute", action="store_true", help="Call the model and execute through the frontend proxy")
    action.add_argument("--replay", action="store_true", help="Re-run published guided views without a model key")
    parser.add_argument("--mode", choices=("baseline", "guided", "both"), default="both")
    parser.add_argument("--cases", help="Comma-separated case numbers for a small preflight, for example 1,7")
    parser.add_argument("--base-url", default="http://localhost:3000")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--env-file", type=Path, default=ROOT.parent / "research" / ".env")
    parser.add_argument("--ledger", type=Path, default=ROOT.parent / "research" / "logs" / "model-usage.sqlite3")
    parser.add_argument("--output", type=Path, default=ROOT / "local-results" / "llm")
    parser.add_argument("--frontend", type=Path, default=ROOT.parent / "rsi-data-platform")
    parser.add_argument("--publish-views", action="store_true", help="Copy successful guided graphs to frontend public/generated")
    args = parser.parse_args()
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
                row["error"] = "{}: {}".format(type(error).__name__, error)[:500]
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

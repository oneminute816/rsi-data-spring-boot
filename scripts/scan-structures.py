"""Audit all original SpreadsheetBench tasks against the ten published Skill graphs.

This is retrieval and executable-coverage analysis, not a 912-task solver.
The full per-task index stays in local-results; only aggregates are publishable.
"""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "local-results" / "full-dataset" / "all_data_912_v0.1"
STOP = set("a an and are as at be by can column columns data do does for from how i in into is it of on or output row rows sheet sheets should that the this to use using what when which with without you".split())


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def terms(text):
    return Counter(word for word in re.findall(r"[a-z]{3,}", text.lower()) if word not in STOP)


def vectors(records):
    documents = [terms(record["instruction"]) for record in records]
    document_frequency = Counter(word for document in documents for word in document)
    count = len(documents)
    weights = {word: math.log((count + 1) / (frequency + 1)) + 1
               for word, frequency in document_frequency.items()}
    result = []
    for document in documents:
        weighted = {word: (1 + math.log(frequency)) * weights[word]
                    for word, frequency in document.items()}
        norm = math.sqrt(sum(value * value for value in weighted.values()))
        result.append({word: value / norm for word, value in weighted.items()} if norm else {})
    return result


def similarity(left, right):
    return sum(weight * right.get(word, 0) for word, weight in left.items())


def workbook_status(source, record):
    task_dir = source / record["spreadsheet_path"]
    task_id = record["id"]
    return all((task_dir / "{}_{}_{}.xlsx".format(case, task_id, kind)).is_file()
               for case in (1, 2, 3) for kind in ("input", "answer"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--plan", action="store_true")
    action.add_argument("--execute", action="store_true")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                        help="Directory containing the original dataset.json and spreadsheet/")
    parser.add_argument("--output", type=Path, default=ROOT / "local-results" / "structure-scan")
    args = parser.parse_args()
    manifest = args.source / "dataset.json"
    if not manifest.is_file():
        raise FileNotFoundError("Original dataset.json is required: {}".format(manifest))
    records = read_json(manifest)
    manual = read_json(ROOT / "bench" / "tasks.json")
    for record in records:
        record["id"] = str(record["id"])
    if len(records) != 912 or len({record["id"] for record in records}) != 912 or len(manual) != 10:
        raise ValueError("Expected 912 distinct original tasks and ten manual structures")
    manual_ids = {task["id"] for task in manual}
    if not manual_ids.issubset({record["id"] for record in records}):
        raise ValueError("A manual task is missing from the original dataset")
    if args.plan:
        print(json.dumps({"dataset_records": len(records), "manual_graphs": len(manual),
                          "search_queries": len(records), "model_calls": 0,
                          "full_index": str(args.output / "all-retrieval.json"),
                          "public_aggregate": str(args.output / "summary.json")}, indent=2))
        return

    record_vectors = vectors(records)
    reference = {record["id"]: (record, vector) for record, vector in zip(records, record_vectors)
                 if record["id"] in manual_ids}
    manual_by_id = {task["id"]: task for task in manual}
    results = []
    for record, query in zip(records, record_vectors):
        candidates = []
        for reference_id, (example, example_vector) in reference.items():
            if example["instruction_type"] != record["instruction_type"]:
                continue
            candidates.append({"case": manual_by_id[reference_id]["case_number"],
                               "example_task": reference_id,
                               "operation": manual_by_id[reference_id]["skill"],
                               "similarity": round(similarity(query, example_vector), 4)})
        candidates.sort(key=lambda item: (-item["similarity"], item["case"]))
        results.append({"task": record["id"], "type": record["instruction_type"],
                        "has_three_pairs": workbook_status(args.source, record),
                        "execution_status": "published_graph" if record["id"] in manual_ids else "unsupported_task_specific_skill",
                        "retrieved": candidates[:3]})

    unsupported = [item for item in results if item["execution_status"] != "published_graph"]
    bins = {"0-0.2": 0, "0.2-0.4": 0, "0.4-0.6": 0, "0.6-0.8": 0, "0.8-1": 0}
    for item in unsupported:
        score = item["retrieved"][0]["similarity"] if item["retrieved"] else 0
        key = list(bins)[min(int(score * 5), 4)]
        bins[key] += 1
    nearest = sorted(unsupported, key=lambda item: -(item["retrieved"][0]["similarity"]
                                                    if item["retrieved"] else 0))[:10]
    source_sha256 = hashlib.sha256(manifest.read_bytes()).hexdigest()
    summary = {
        "dataset_version": "SpreadsheetBench v0.1",
        "source_dataset_sha256": source_sha256,
        "total_tasks": len(results),
        "manual_graphs_and_executable_task_ids": len(manual),
        "retrieval_evaluated": len(results),
        "runtime_executed_in_this_scan": 0,
        "previously_replayed_exact_tasks": len(manual),
        "unsupported_for_current_java_skills": len(unsupported),
        "missing_three_workbook_pairs": sum(not item["has_three_pairs"] for item in results),
        "irregular_workbook_task_ids": [item["task"] for item in results if not item["has_three_pairs"]],
        "unsupported_top1_similarity_bins": bins,
        "highest_similarity_unsupported": [
            {"task": item["task"], "suggested_example": item["retrieved"][0]["example_task"],
             "similarity": item["retrieved"][0]["similarity"], "executable": False}
            for item in nearest if item["retrieved"]],
        "method": "TF-IDF cosine on original instruction words; retrieve among ten manual graphs of the same instruction type",
        "limit": "Similarity proposes a graph; it does not prove its Java Skill accepts a new workbook. New task IDs are deliberately not executed or scored.",
    }
    write_json(args.output / "all-retrieval.json", results)
    write_json(args.output / "summary.json", summary)
    print(json.dumps({key: summary[key] for key in
                      ("total_tasks", "retrieval_evaluated", "unsupported_for_current_java_skills",
                       "missing_three_workbook_pairs", "unsupported_top1_similarity_bins")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

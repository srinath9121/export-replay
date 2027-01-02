"""Reference adapter for cross-engine tests; uses the actual local application."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from export_replay_app import compare_files, read_orders, parse_paise
from prepare_csv import prepare, compare_prepared


def run(source, report, scoped=False):
    def file(text, name):
        return {"text": text, "name": name + ".csv", "column": "order_id"}

    files = {role: file(text, role) for role, text in (("source", source), ("report", report))}
    if scoped:
        prepared = [prepare(f['text'], f['name'], 'order_id', 'order_date', 'order_total_inr',
                            scope_column='supplier') for f in files.values()]
        result = compare_prepared(*prepared, amounts=True)
        files = {role: value['payload'] for role, value in zip(files, prepared)}
    else:
        result = compare_files({**files, "compare_amounts": True})
    counts = {
        "Missing": result["missing"], "Extra": result["extra"],
        "Duplicate": result["duplicates"],
        "Amount changed": result["amount_check"]["changed"],
        "Amount not checked": result["amount_check"]["uncheckable"],
    }
    verdict = ("INCOMPLETE" if not result["source_rows"] or not result["report_rows"]
               else "FAIL" if any(counts[k] for k in counts if k != "Amount not checked")
               else "INCOMPLETE" if counts["Amount not checked"] else "PASS")
    totals = {}
    for role, f in files.items():
        records, _, values = read_orders(f, role, True)
        amounts = [parse_paise(values[start][1]) for _, start, _ in records]
        totals[role] = {"count": len(records), "total": str(sum(amounts)) if None not in amounts else None}
    findings = [
        {"kind": item["kind"], "id": json.dumps([item["scope_id"], item["id"]], ensure_ascii=False, separators=(",", ":")) if scoped else item["id"], "role": item["file"],
         **{e["role"].lower(): {"count": e["row_count"],
                               "lines": [row["start"] for row in e["rows"]]}
            for e in item["evidence"]}}
        for item in result["findings"]
    ]
    return {"verdict": verdict, "counts": counts, "compared": result["amount_check"]["compared"],
            "skipped": result["amount_check"]["skipped_repeated"], "totals": totals,
            "findings": findings, "finding_count": result["finding_count"]}


if __name__ == "__main__":
    # ASCII JSON transport keeps the test independent of Windows console encoding.
    inputs = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    print(json.dumps([run(case["source"], case["report"], case.get("scoped", False)) for case in inputs]))

"""Generate and verify the synthetic 10,000-order reconciliation benchmark."""
import argparse
import csv
import io
from collections import Counter
from pathlib import Path

from export_replay_app import (
    AMOUNT_CHANGED, DUPLICATED, EXTRA, MAX_FILE, MAX_ROWS, MISSING, REPORT,
    SIZE, SOURCE, STATUS_CHANGED, compare_files, generate_benchmark, order_id,
)

ROOT = Path(__file__).resolve().parent


def ids(numbers):
    return {order_id(n) for n in numbers}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(files):
    raw = {name: data.decode("utf-8") for name, data in files.items()}
    require(all(len(data) <= MAX_FILE for data in files.values()) and SIZE <= MAX_ROWS,
            "Benchmark exceeds current upload limits.")
    rows = {name: list(csv.DictReader(io.StringIO(text))) for name, text in raw.items()}
    require(all(len(records) == SIZE for records in rows.values()),
            "Expected 10,000 rows in each CSV.")
    result = compare_files({
        role: {"name": name, "column": "order_id", "text": raw[name]}
        for role, name in (("source", SOURCE), ("report", REPORT))
    })
    actual = {
        kind: {f["id"] for f in result["findings"] if f["kind"] == kind}
        for kind in ("Missing", "Extra", "Duplicate")
    }
    require(actual == {"Missing": ids(MISSING), "Extra": ids(EXTRA), "Duplicate": ids(DUPLICATED)}
            and result["finding_count"] == len(MISSING) + len(EXTRA) + len(DUPLICATED),
            "App ID findings differ from the benchmark's expected results.")
    for finding in result["findings"]:
        records = rows[SOURCE if finding["file"] == "Source" else REPORT]
        require(all(records[line - 2]["order_id"] == finding["id"] for line in finding["lines"]),
                "Finding points to a row for a different order.")

    source_by_id = {r["order_id"]: r for r in rows[SOURCE]}
    report_by_id = {r["order_id"]: r for r in rows[REPORT]}
    source_counts = Counter(r["order_id"] for r in rows[SOURCE])
    report_counts = Counter(r["order_id"] for r in rows[REPORT])
    matched = {key for key in source_by_id.keys() & report_by_id.keys()
               if source_counts[key] == report_counts[key] == 1}
    for field, expected in (("order_total_inr", AMOUNT_CHANGED), ("status", STATUS_CHANGED)):
        changed = {key for key in matched if source_by_id[key][field] != report_by_id[key][field]}
        require(changed == ids(expected), f"Unexpected changes in {field}.")
    print("Rows per file: 10,000")
    print(f"Detected by app: {result['missing']} missing, {result['extra']} extra, "
          f"{result['duplicates']} duplicate groups.")
    print(f"Planted, not detected by app: {len(AMOUNT_CHANGED)} amount changes, "
          f"{len(STATUS_CHANGED)} status changes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Regenerate the two benchmark CSVs.")
    options = parser.parse_args()
    expected = generate_benchmark()
    if options.write:
        check(expected)
        for name, data in expected.items():
            (ROOT / name).write_bytes(data)
    else:
        existing = {name: (ROOT / name).read_bytes() for name in expected}
        require(existing == expected, "CSV files differ from the reproducible fixtures.")
        check(existing)


if __name__ == "__main__":
    main()

"""Generate and verify the synthetic 10,000-order reconciliation benchmark."""
import argparse
import csv
import io
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from export_replay_app import MAX_FILE, MAX_ROWS, compare_files


SIZE = 10_000
MISSING = {907, 1112, 1983, 2381, 3077, 3659, 4210, 5577, 6109, 7238, 8581, 9811}
DUPLICATED = {341, 933, 1717, 2910, 4401, 6500, 9055}
EXTRA = set(range(SIZE + 1, SIZE + 6))
AMOUNT_CHANGED = {511, 1854, 3126, 4753, 6915, 8204}
STATUS_CHANGED = {775, 2387, 5702, 9619}
FIELDS = ("order_id", "store_id", "order_date", "order_total_inr", "status")
SOURCE = "benchmark-source.csv"
REPORT = "benchmark-report.csv"
ROOT = Path(__file__).resolve().parent


def order_id(n):
    return f"ORD-{n:05d}"


def amount(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def status(n):
    return "cancelled" if n % 37 == 0 else ("pending" if n % 13 == 0 else "completed")


def row(n, report=False):
    day = date(2026, 11, 1) + timedelta(days=min(n - 1, SIZE - 1) * 30 // SIZE)
    cents = 5_000 + (n * 7919 + n * n * 17) % 995_000
    return (
        order_id(n),
        f"HYD-{(n - 1) % 4 + 1:02d}",
        day.isoformat(),
        amount(cents + (2_500 if report and n in AMOUNT_CHANGED else 0)),
        "refunded" if report and n in STATUS_CHANGED else status(n),
    )


def dumps(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def generate():
    source = [row(n) for n in range(1, SIZE + 1)]
    report = []
    for n in range(1, SIZE + 1):
        if n not in MISSING:
            report.append(row(n, report=True))
            if n in DUPLICATED:
                report.append(report[-1])
    report.extend(row(n) for n in sorted(EXTRA))
    return {SOURCE: dumps(source), REPORT: dumps(report)}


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
    expected = generate()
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

"""Export Replay local preview.

Run this file with Python 3.11+, then open http://127.0.0.1:8765.
Choose "Try sample" to compare two fictional exports.
For your own exports, use one row per order and matched report scope.
The optional INR check expects order_date (YYYY-MM-DD) and order_total_inr
(a non-negative INR total with at most two decimal places). Raw item-level
exports, other currencies, and payment/refund reconciliation are not supported.
"""
import csv
import io
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}"
MIB = 1024 * 1024
MAX_FILE = 2 * MIB
MAX_ROWS = 25_000
MAX_COMPARE_FILE = 10 * MIB
MAX_COMPARE_ROWS = 50_000
# Two CSVs may each roughly double in size when quoted as JSON.
MAX_REQUEST = 4 * MAX_COMPARE_FILE + 4096
MAX_DISPLAY = 500
MAX_PREVIEW_ROWS = 6
MAX_PREVIEW_CHARS = 1200
MAX_SHOPS = 16
MAX_ARRIVAL_BYTES = 4 * 1024 * 1024
MAX_ARRIVAL_REQUEST = 6 * MAX_ARRIVAL_BYTES + 65536


# Reproducible synthetic benchmark shared by the local replay and benchmark.py.
SIZE = 10_000
MISSING = {907, 1112, 1983, 2381, 3077, 3659, 4210, 5577, 6109, 7238, 8581, 9811}
DUPLICATED = {341, 933, 1717, 2910, 4401, 6500, 9055}
EXTRA = set(range(SIZE + 1, SIZE + 6))
AMOUNT_CHANGED = {511, 1854, 3126, 4753, 6915, 8204}
STATUS_CHANGED = {775, 2387, 5702, 9619}
FIELDS = ("order_id", "store_id", "order_date", "order_total_inr", "status")
SOURCE = "benchmark-source.csv"
REPORT = "benchmark-report.csv"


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


def generate_benchmark():
    source = [row(n) for n in range(1, SIZE + 1)]
    report = []
    for n in range(1, SIZE + 1):
        if n not in MISSING:
            report.append(row(n, report=True))
            if n in DUPLICATED:
                report.append(report[-1])
    report.extend(row(n) for n in sorted(EXTRA))
    return {SOURCE: dumps(source), REPORT: dumps(report)}



def benchmark_replay(compare_amounts=False):
    files = generate_benchmark()
    inputs = {
        role: {"name": name, "column": "order_id", "text": files[name].decode("utf-8")}
        for role, name in (("source", SOURCE), ("report", REPORT))
    }

    # Derive expected positions from fixture definitions, not comparison output.
    # CSV rows start at line 2 after the header.
    expected = [("Missing", order_id(n), "Source", (n + 1,)) for n in sorted(MISSING)]
    extra_start = SIZE - len(MISSING) + len(DUPLICATED) + 2
    expected.extend(("Extra", order_id(n), "Report", (line,))
                    for line, n in enumerate(sorted(EXTRA), extra_start))
    for n in sorted(DUPLICATED):
        line = n + 1 - sum(m < n for m in MISSING) + sum(d < n for d in DUPLICATED)
        expected.append(("Duplicate", order_id(n), "Report", (line, line + 1)))
    if compare_amounts:
        inputs["compare_amounts"] = True
        for n in sorted(AMOUNT_CHANGED):
            report_line = n + 1 - sum(m < n for m in MISSING) + sum(d < n for d in DUPLICATED)
            expected.append(("Amount changed", order_id(n), "Both", (n + 1, report_line)))
    return inputs, (SIZE, SIZE, tuple(expected))


DEMO = {
    "source": {"name": "source.csv", "column": "order_id",
               "text": "order_id\n101\n102\n103\n104\n"},
    "report": {"name": "report.csv", "column": "order_id",
               "text": "order_id\n101\n102\n102\n104\n105\n"},
}
REPLAY_CASES = {
    "sample": {
        "title": "Original sample",
        "note": "A missing order, an extra order, and a duplicate.",
        "context": "This starter case is entirely fictional; it is not based on a reported incident.",
        "simulation": "Four source rows become five report rows: one ID disappears, one repeats, and a new ID appears.",
        "inputs": DEMO,
        "expected": (
            4, 5, (
                ("Missing", "103", "Source", (4,)),
                ("Extra", "105", "Report", (6,)),
                ("Duplicate", "102", "Report", (3, 4)),
            ),
        ),
    },
    # Synthetic case inspired by a documented missing-order-ID incident.
    # The duplicate and equal totals are deliberate test inputs, not incident details.
    # https://help.sarasanalytics.com/en_US/2026/daton-january-2026
    "equal-counts": {
        "title": "Same row count, wrong orders",
        "note": "Both synthetic files have four rows. The repeated 4102 masks the missing 4103 in the row count.",
        "context": "Daton reported that a transaction batch boundary caused some order IDs to be missed.",
        "simulation": "Four rows and the same INR total in each file. We removed one order and repeated another. The duplicate is part of our example, not the reported bug.",
        "reference_url": "https://help.sarasanalytics.com/en_US/2026/daton-january-2026",
        "reference_label": "Daton release notes",
        "button_id": "equal-case",
        "button_text": "Try 4-row replay",
        "inputs": {
            "source": {"name": "example-source.csv", "column": "order_id",
                       "text": "order_id,order_date,order_total_inr\n"
                               "4101,2026-01-14,1250.00\n4102,2026-01-14,799.00\n"
                               "4103,2026-01-14,799.00\n4104,2026-01-14,459.50\n"},
            "report": {"name": "example-report.csv", "column": "order_id",
                       "text": "order_id,order_date,order_total_inr\n"
                               "4101,2026-01-14,1250.00\n4102,2026-01-14,799.00\n"
                               "4102,2026-01-14,799.00\n4104,2026-01-14,459.50\n"},
        },
        "expected": (
            4, 4, (
                ("Missing", "4103", "Source", (4,)),
                ("Duplicate", "4102", "Report", (3, 4)),
            ),
        ),
    },
    "benchmark": {
        "title": "10,000-row reconciliation benchmark",
        "note": "This ID check does not compare the 6 planted amount changes or 4 planted status changes.",
        "context": "Synthetic orders from four fictional stores across 30 days. Both files have 10,000 rows.",
        "simulation": "We removed 12 orders, added 5 extra IDs and repeated 7 others. The matched row counts hide all three problems.",
        "provenance": "Synthetic benchmark",
        "expected_summary": "12 missing · 5 extra · 7 repeated IDs",
        "button_id": "demo",
        "button_text": "Try 10,000-row sample",
    },
    "benchmark-amounts": {
        "title": "10,000-row amount check",
        "note": "Six otherwise matched orders have a ₹25.00 change. Status changes are not compared.",
        "context": "The same fictional 10,000-row files, this time with the optional amount check.",
        "simulation": "Open a flagged order to see both original rows and the exact difference.",
        "provenance": "Synthetic benchmark",
        "expected_summary": "6 changed amounts · 24 ID findings",
        "button_id": "amount-case",
        "button_text": "Try the amount check",
    },
}


def read_orders(file, role, compare_amounts=False):
    """Return order IDs, original line ranges, and optional order-level values."""
    if not isinstance(file, dict):
        raise ValueError(f"Choose a {role.lower()} CSV.")
    raw, column, name = (file.get(key) for key in ("text", "column", "name"))
    if not all(isinstance(value, str) for value in (raw, column, name)):
        raise ValueError(f"{role}: choose a CSV and specify its ID column.")
    label = f"{role} ({name[:150]})"
    if len(raw.encode("utf-8")) > MAX_COMPARE_FILE:
        raise ValueError(f"{label}: the file exceeds the {MAX_COMPARE_FILE // MIB} MiB limit.")
    if not column or len(column) > 100:
        raise ValueError(f"{label}: enter the exact ID column name.")
    raw = raw.removeprefix("\ufeff")
    reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
    try:
        header = next(reader, [])
        if header.count(column) != 1:
            raise ValueError(f"{label}: expected one column named {column!r}.")
        index = header.index(column)
        order_values = {}
        if compare_amounts:
            for required in ("order_date", "order_total_inr"):
                if header.count(required) != 1 or required == column:
                    raise ValueError(f"{label}: the amount check needs a separate {required!r} column.")
            date_index = header.index("order_date")
            amount_index = header.index("order_total_inr")
        orders = []
        while True:
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"{label}, line {line}: expected {len(header)} columns, found {len(row)}.")
            order_id = row[index]
            if not order_id.strip() or "\0" in order_id:
                raise ValueError(f"{label}, line {line}: the order ID is blank or invalid.")
            if len(order_id) > 256:
                raise ValueError(f"{label}, line {line}: the order ID exceeds 256 characters.")
            orders.append((order_id, line, reader.line_num))
            if compare_amounts:
                order_values[line] = (row[date_index].strip(), row[amount_index].strip())
            if len(orders) > MAX_COMPARE_ROWS:
                raise ValueError(f"{label}: use no more than {MAX_COMPARE_ROWS:,} data rows.")
        return orders, raw, order_values
    except csv.Error as error:
        raise ValueError(f"{label}: could not read CSV near line {reader.line_num}.") from error


def parse_paise(value):
    """Read a non-negative decimal INR amount without using floating point."""
    if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
        return None
    whole, _, fraction = value.partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def is_iso_day(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def compare_order_amounts(locations, order_values):
    """Check amount only when exactly one row on each side describes the same day."""
    source, report = locations["Source"], locations["Report"]
    summary = {"compared": 0, "changed": 0, "uncheckable": 0, "skipped_repeated": 0}
    findings = []
    for key in sorted(source.keys() & report.keys()):
        if len(source[key]) != 1 or len(report[key]) != 1:
            summary["skipped_repeated"] += 1
            continue
        lines = [source[key][0][0], report[key][0][0]]
        source_day, source_amount = order_values["Source"][lines[0]]
        report_day, report_amount = order_values["Report"][lines[1]]
        before, after = parse_paise(source_amount), parse_paise(report_amount)
        reasons = []
        if not (is_iso_day(source_day) and is_iso_day(report_day)):
            reasons.append("Use a valid YYYY-MM-DD order date in both files.")
        elif source_day != report_day:
            reasons.append("The order dates differ.")
        for role, raw, paise in (("Source", source_amount, before), ("Report", report_amount, after)):
            if paise is None:
                reason = "is blank" if not raw else "is not a valid INR amount"
                reasons.append(f"{role} amount {reason}.")
        item = {"id": key, "file": "Both", "lines": lines, "row_count": 2}
        if reasons:
            summary["uncheckable"] += 1
            findings.append({**item, "kind": "Amount not checked", "detail": " ".join(reasons)})
            continue
        summary["compared"] += 1
        if before == after:
            continue
        summary["changed"] += 1
        delta = after - before
        change = ("+" if delta > 0 else "−") + "₹" + amount(abs(delta))
        detail = f"Source ₹{amount(before)} → Report ₹{amount(after)} ({change})"
        findings.append({**item, "kind": "Amount changed", "detail": detail})
    return summary, findings


def findings_csv(findings, file_names):
    """Export the findings and their evidence, not the original CSV records."""
    def spreadsheet_text(value):
        # Prevent data read from a file from becoming a spreadsheet formula.
        prefixes = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
        if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(prefixes):
            return "'" + value
        return value

    output = io.StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow(("finding_type", "order_id", "file_role", "file_name", "csv_line_numbers"))
    for item in findings:
        evidence = ([(role, [line]) for role, line in zip(("Source", "Report"), item["lines"])]
                    if item["file"] == "Both" else [(item["file"], item["lines"])])
        for role, lines in evidence:
            writer.writerow((
                item["kind"], spreadsheet_text(item["id"]), role,
                spreadsheet_text(file_names[role]),
                "; ".join(str(line) for line in lines),
            ))
    return output.getvalue()


def compare_files(payload):
    """Validate both files, then run the comparison against in-memory SQLite."""
    if not isinstance(payload, dict):
        raise ValueError("Choose two CSV files.")
    compare_amounts = payload.get("compare_amounts") is True
    source, source_text, source_values = read_orders(payload.get("source"), "Source", compare_amounts)
    report, report_text, report_values = read_orders(payload.get("report"), "Report", compare_amounts)
    findings = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE source (order_id TEXT NOT NULL, line_no INTEGER)")
        db.execute("CREATE TABLE report (order_id TEXT NOT NULL, line_no INTEGER)")
        db.executemany("INSERT INTO source VALUES (?, ?)", ((key, start) for key, start, _ in source))
        db.executemany("INSERT INTO report VALUES (?, ?)", ((key, start) for key, start, _ in report))

        missing = db.execute("""
            SELECT order_id FROM source EXCEPT SELECT order_id FROM report
            ORDER BY order_id
        """).fetchall()
        extra = db.execute("""
            SELECT order_id FROM report EXCEPT SELECT order_id FROM source
            ORDER BY order_id
        """).fetchall()

        locations = {"Source": {}, "Report": {}}
        for role, records in (("Source", source), ("Report", report)):
            for order_id, start, end in records:
                locations[role].setdefault(order_id, []).append((start, end))

        def add(kind, order_id, role):
            spans = locations[role][order_id]
            findings.append({
                "kind": kind, "id": order_id, "file": role,
                "lines": [start for start, _ in spans], "row_count": len(spans),
            })

        for (order_id,) in missing:
            add("Missing", order_id, "Source")
        for (order_id,) in extra:
            add("Extra", order_id, "Report")

        duplicate_count = 0
        for role, query in (
            ("Report", "SELECT order_id FROM report GROUP BY order_id HAVING COUNT(*) > 1 ORDER BY order_id"),
            ("Source", "SELECT order_id FROM source GROUP BY order_id HAVING COUNT(*) > 1 ORDER BY order_id"),
        ):
            for (order_id,) in db.execute(query):
                duplicate_count += 1
                add("Duplicate", order_id, role)

    amount_result = {}
    if compare_amounts:
        summary, amount_findings = compare_order_amounts(locations, {"Source": source_values, "Report": report_values})
        findings.extend(amount_findings)
        amount_result["amount_check"] = summary
    file_names = {role: payload[role.lower()]["name"][:150] for role in ("Source", "Report")}
    # Use the same newline handling as the CSV reader, including quoted multiline fields.
    raw_lines = {role: io.StringIO(raw, newline="").readlines()
                 for role, raw in (("Source", source_text), ("Report", report_text))}

    def preview_for(role, order_id):
        spans = locations[role].get(order_id, ())
        previews = []
        for start, end in spans[:MAX_PREVIEW_ROWS]:
            raw_row = "".join(raw_lines[role][start - 1:end])
            if raw_row.endswith("\r\n"):
                raw_row = raw_row[:-2]
            elif raw_row.endswith(("\r", "\n")):
                raw_row = raw_row[:-1]
            previews.append({
                "start": start, "end": end, "text": raw_row[:MAX_PREVIEW_CHARS],
                "truncated": len(raw_row) > MAX_PREVIEW_CHARS,
            })
        return {"role": role, "file_name": file_names[role], "row_count": len(spans), "rows": previews}

    return {
        **amount_result,
        "source_rows": len(source), "report_rows": len(report),
        "missing": len(missing), "extra": len(extra), "duplicates": duplicate_count,
        "finding_count": len(findings),
        "findings": [
            {**item, "lines": item["lines"][:12],
             "evidence": [preview_for(role, item["id"]) for role in ("Source", "Report")]}
            for item in findings[:MAX_DISPLAY]
        ],
        "findings_csv": findings_csv(findings, file_names),
    }


def run_replay_case(case_id):
    if not isinstance(case_id, str) or case_id not in REPLAY_CASES:
        raise ValueError("Unknown replay case.")
    case = REPLAY_CASES[case_id]
    inputs, expected = (benchmark_replay(case_id == "benchmark-amounts")
                        if case_id in ("benchmark", "benchmark-amounts")
                        else (case["inputs"], case["expected"]))
    result = compare_files(inputs)
    actual = (
        result["source_rows"], result["report_rows"],
        tuple((row["kind"], row["id"], row["file"], tuple(row["lines"]))
              for row in result["findings"]),
    )
    result["replay"] = {
        "title": case["title"], "note": case["note"],
        "matches_expected": actual == expected and result["finding_count"] == len(expected[2]),
        "source_name": inputs["source"]["name"],
        "report_name": inputs["report"]["name"],
    }
    return result


def shop_list(value, label):
    if not isinstance(value, list) or len(value) > MAX_SHOPS:
        raise ValueError(f"{label}: enter up to {MAX_SHOPS} shop IDs.")
    if any(not isinstance(shop, str) or not shop or len(shop) > 64
           or shop.strip() != shop or not shop.isprintable() for shop in value):
        raise ValueError(f"{label}: use shop IDs of 1 to 64 visible characters.")
    if len(set(value)) != len(value):
        raise ValueError(f"{label}: list each shop only once.")
    return value


def read_shop_file(raw, day):
    """Read the shop and date from every row, not from a filename."""
    if len(raw.encode("utf-8")) > MAX_FILE:
        raise ValueError("This file exceeds 2 MiB.")
    reader = csv.reader(io.StringIO(raw.removeprefix("\ufeff"), newline=""), strict=True)
    try:
        header = next(reader, [])
        if any(header.count(key) != 1 for key in ("store_id", "order_date")):
            raise ValueError("Expected exactly one store_id and one order_date column.")
        shop_col, day_col = map(header.index, ("store_id", "order_date"))
        shop, count = None, 0
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"Wrong number of columns near line {reader.line_num}.")
            row_shop = row[shop_col]
            if not row_shop or len(row_shop) > 64 or not row_shop.isprintable() or row_shop.strip() != row_shop:
                raise ValueError(f"Invalid store_id near line {reader.line_num}.")
            if row[day_col] != day:
                raise ValueError(f"Wrong report date near line {reader.line_num}; expected {day}.")
            if shop is not None and row_shop != shop:
                raise ValueError("Contains multiple shops. Choose one CSV per shop.")
            shop = row_shop
            count += 1
            if count > MAX_ROWS:
                raise ValueError("Use no more than 25,000 data rows per file.")
        if not count:
            raise ValueError("No data rows. An empty file does not confirm zero sales.")
        return shop, count
    except csv.Error as error:
        raise ValueError(f"Could not read CSV near line {reader.line_num}.") from error


def check_arrivals(payload):
    """Check expected shop coverage independently of the files received."""
    if not isinstance(payload, dict):
        raise ValueError("Choose a report date and enter the expected shops.")
    sample = payload.get("sample")
    if sample is not None:
        if sample not in ("missing", "complete"):
            raise ValueError("Unknown daily sample.")
        shops = ["Ameerpet", "Madhapur", "Gachibowli", "Kukatpally"]
        day = "2026-12-08"
        payload = {"day": day, "expected": shops, "zero": [], "files": [
            {"name": f"{shop}.csv", "text": f"order_id,store_id,order_date\n{i},{shop},{day}\n"}
            for i, shop in enumerate(shops if sample == "complete" else shops[:3], start=1)
        ]}
    day = payload.get("day")
    try:
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError:
        raise ValueError("Choose a valid report date.") from None
    expected = shop_list(payload.get("expected"), "Expected shops")
    if not expected:
        raise ValueError("Enter at least one expected shop.")
    zero = set(shop_list(payload.get("zero", []), "Confirmed zero-sales shops"))
    if zero.difference(expected):
        raise ValueError("Only expected shops can be confirmed as zero sales.")
    files = payload.get("files", [])
    if not isinstance(files, list) or len(files) > MAX_SHOPS:
        raise ValueError(f"Choose up to {MAX_SHOPS} CSV files.")
    if any(not isinstance(file, dict) or not isinstance(file.get("name"), str)
           or not isinstance(file.get("text"), str) for file in files):
        raise ValueError("Choose valid CSV files.")
    if sum(len(file["text"].encode("utf-8")) for file in files) > MAX_ARRIVAL_BYTES:
        raise ValueError("All daily files together must be no larger than 4 MiB.")
    received = {shop: [] for shop in expected}
    issues = []
    for file in files:
        name = file["name"][:150] or "Unnamed file"
        try:
            shop, count = read_shop_file(file["text"], day)
            if shop not in received:
                raise ValueError(f"Shop {shop!r} isn't on the expected list.")
        except ValueError as error:
            issues.append({"file": name, "reason": str(error)})
            continue
        received[shop].append({"name": name, "rows": count})
    results = []
    for shop, arrivals in received.items():
        state = ("conflict" if len(arrivals) > 1 or (arrivals and shop in zero)
                 else "received" if arrivals else "zero" if shop in zero else "missing")
        results.append({"shop": shop, "state": state, "files": arrivals, "zero_confirmed": shop in zero})
    accounted = sum(row["state"] in ("received", "zero") for row in results)
    return {"day": day, "sample": sample, "all_accounted": accounted == len(expected) and not issues,
            "accounted": accounted, "shops": results, "issues": issues}


def render_replay_cards():
    cards = []
    for case_id, summary in (
        ("equal-counts", "4 rows each · 1 missing, 1 repeated. Based on a Daton incident."),
        ("benchmark", "10,000 rows each · 12 missing, 5 extra, 7 repeated."),
        ("benchmark-amounts", "10,000 rows each · 6 changed INR amounts."),
    ):
        case = REPLAY_CASES[case_id]
        source = (
            f'<a href="{escape(case["reference_url"])}" target="_blank" rel="noopener noreferrer">'
            f'{escape(case["reference_label"])}</a>'
            if "reference_url" in case else ""
        )
        cards.append(f"""
<article class="case-card">
  <div><h3>{escape(case["title"])}</h3><p class="hint">{escape(summary)}</p>{source}</div>
  <button id="{escape(case["button_id"])}" data-replay="{escape(case_id)}" class="secondary"
          type="button" aria-label="{escape(case["button_text"])}">Run sample</button>
</article>""")
    return "\n".join(cards)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Export Replay</title>
<style>
:root {
  color-scheme: light;
  --page: #f5f7f6;
  --surface: #fff;
  --ink: #172a23;
  --muted: #52635a;
  --line: #d6dfd9;
  --accent: #12563f;
  --accent-dark: #0b422f;
  --accent-soft: #eaf3ee;
  --error: #9a3026;
  --mono: ui-monospace, Consolas, monospace;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--page); color: var(--ink); font: 16px/1.5 system-ui, sans-serif; }
main { max-width: 880px; margin: auto; padding: 26px 24px 52px; }
header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px; padding-bottom: 15px; border-bottom: 1px solid var(--line); }
.brand { font-weight: 750; }
.local, .hint, .meta { color: var(--muted); font-size: .875rem; overflow-wrap: anywhere; }
.intro { padding: 26px 0 14px; }
h1 { font-size: clamp(28px, 5vw, 44px); letter-spacing: -.042em; line-height: 1.1; margin: 0 0 8px; }
h2 { font-size: 1.2rem; line-height: 1.3; margin: 0 0 6px; }
p { margin: 0 0 9px; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: clamp(14px, 3vw, 24px); }
.inputs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
fieldset { min-width: 0; margin: 0; padding: 0; border: 0; }
.file-box { min-width: 0; padding: 13px; border: 1px solid var(--line); border-radius: 8px; }
.file-box label { margin: 0; font-size: 1rem; }
.file-box .hint { margin: 2px 0 10px; }
label { display: block; margin: 8px 0 4px; font-weight: 650; font-size: .875rem; }
input, textarea { color: var(--ink); font: inherit; font-size: .875rem; }
input[type=file] { width: 100%; padding: 1px; cursor: pointer; }
input::file-selector-button { margin-right: 8px; padding: 7px 9px; border: 1px solid #b0c6b9; border-radius: 6px; background: var(--accent-soft); color: var(--accent-dark); font: inherit; font-weight: 650; cursor: pointer; }
input::file-selector-button:hover { background: #dcece3; }
input[type=text], input[type=date], textarea { width: 100%; padding: 8px 10px; border: 1px solid #92a59a; border-radius: 6px; background: var(--surface); }
textarea { resize: vertical; }
button { min-height: 42px; cursor: pointer; border: 1px solid var(--accent); border-radius: 7px; padding: 8px 14px; background: var(--accent); color: white; font: inherit; font-weight: 650; }
button:hover { background: var(--accent-dark); }
button.secondary { color: var(--accent-dark); background: var(--surface); border-color: #aabcb1; }
button.secondary:hover { background: var(--accent-soft); }
button:disabled { opacity: .55; cursor: wait; }
:focus-visible { outline: 3px solid #197653; outline-offset: 3px; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 0; }
.file-limit { margin: 10px 0 0; }
details > summary { cursor: pointer; color: var(--accent-dark); font-weight: 650; padding: 9px 1px; }
details > summary:hover { text-decoration: underline; text-underline-offset: 3px; }
.options { margin-top: 7px; }
.options > summary { font-size: .875rem; }
.options .inputs { padding: 0 0 3px; }
.options .hint { margin: 4px 0 0; }
.check-label { display: flex; gap: 7px; align-items: center; }
.check-label input { margin: 0; accent-color: var(--accent); width: 1rem; height: 1rem; }
.result-status { margin: 0; color: var(--accent-dark); font-weight: 700; line-height: 1.35; }
.result-status:not(:empty) { margin-top: 15px; padding: 9px 0 4px; }
#status.error, #daily-status.hold, .replay-note.error { color: var(--error); }
#results { margin-top: 3px; }
#metadata, #replay-note, #amount-summary, #comparison-limit, #shown { margin: 5px 0; }
.replay-note { font-size: .875rem; color: var(--accent-dark); }
.counts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); background: var(--accent-soft); border-radius: 7px; margin: 12px 0 9px; }
.metric { padding: 9px 12px; min-width: 0; }
.metric + .metric { border-left: 1px solid var(--line); }
.metric b { display: block; font-size: 1.35rem; font-variant-numeric: tabular-nums; }
.metric span { display: block; font-size: .85rem; color: var(--muted); }
.table-wrap { overflow: auto; }
table { border-collapse: collapse; width: 100%; text-align: left; font-size: .875rem; }
th, td { padding: 8px 6px; border-bottom: 1px solid var(--line); vertical-align: top; overflow-wrap: anywhere; }
th { color: var(--muted); }
tr:last-child td { border-bottom: 0; }
#rows td:nth-child(2) { font-family: var(--mono); }
.panel-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px 12px; margin-top: 13px; }
.panel-head h2 { margin: 0; }
.inspect-toggle { min-height: 32px; border: 0; border-radius: 4px; padding: 2px 4px; background: transparent; color: var(--accent-dark); text-decoration: underline; text-underline-offset: 2px; font-size: .82rem; text-align: left; }
.inspect-toggle:hover { background: var(--accent-soft); }
.proof-row > td { background: var(--page); padding: 9px; }
.proof-grid { display: grid; gap: 8px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.proof-file { background: var(--surface); border: 1px solid var(--line); border-radius: 7px; min-width: 0; padding: 8px; overflow-wrap: anywhere; }
.proof-file h3, .proof-file p { margin: 0 0 4px; font-size: .85rem; }
.proof-file pre { font: .81rem/1.45 var(--mono); white-space: pre-wrap; overflow-wrap: anywhere; background: var(--page); padding: 6px 8px; margin: 2px 0 6px; }
.tools { margin-top: 14px; }
.tools > details { border-bottom: 1px solid var(--line); }
.tools > details > summary { padding: 12px 1px; }
.tool-body { padding: 4px 0 14px; }
.samples { display: grid; gap: 8px; }
.case-card { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; padding: 10px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 7px; }
.case-card h3 { margin: 0 0 2px; font-size: 1rem; }
.case-card p { margin: 0; }
.case-card a { color: var(--accent-dark); font-size: .875rem; text-underline-offset: 2px; }
.daily-issues { color: var(--error); padding-left: 20px; }
@media (max-width: 560px) {
  main { padding: 16px 13px 35px; }
  .intro { padding-top: 20px; }
  .inputs, .proof-grid { grid-template-columns: 1fr; }
  .metric { padding: 7px 6px; }
  .metric span, th, td { font-size: .8rem; }
  th, td { padding-left: 4px; padding-right: 4px; }
}
</style></head>
<body><main>
<header><span class="brand">Export Replay</span><span class="local">Files stay on this computer</span></header>
<div class="intro">
<h1>Compare order exports</h1>
<p class="meta">Find missing, extra, or repeated order IDs before you send a report.</p>
</div>
<section class="card" aria-label="Compare two CSV files">
<form id="comparison" data-max-file="__COMPARE_FILE_BYTES__" data-max-mib="__COMPARE_FILE_MIB__">
<fieldset id="compare-controls" aria-label="Comparison inputs">
<p class="hint" id="file-scope">Use the same shops and dates. Use one row per order, not one per item.</p>
<div class="inputs">
<div class="file-box">
<label for="source">Source CSV</label><p class="hint" id="source-help">The list you expect to match.</p>
<input id="source" type="file" accept=".csv,text/csv" required aria-describedby="source-help file-scope file-limit">
</div>
<div class="file-box">
<label for="report">Report CSV</label><p class="hint" id="report-help">The file you want to check.</p>
<input id="report" type="file" accept=".csv,text/csv" required aria-describedby="report-help file-scope file-limit">
</div>
</div>
<div class="actions">
<button id="run" type="submit">Compare files</button>
<button id="quick-sample" class="secondary" type="button" data-replay="equal-counts">Try sample</button>
</div>
<p class="hint file-limit" id="file-limit">CSV UTF-8 · Up to __COMPARE_ROWS__ rows or __COMPARE_FILE_MIB__ MiB per file, whichever comes first.</p>
<details class="options" id="compare-options">
<summary>Comparison options</summary>
<div class="inputs">
<div><label for="source-key">Source ID column</label><input id="source-key" type="text" value="order_id" maxlength="100" required></div>
<div><label for="report-key">Report ID column</label><input id="report-key" type="text" value="order_id" maxlength="100" required></div>
</div>
<label class="check-label" for="compare-amounts"><input id="compare-amounts" type="checkbox" aria-describedby="amount-help"> Check INR amounts too</label>
<p class="hint" id="amount-help">Both files need <code>order_date</code> (YYYY-MM-DD) and <code>order_total_inr</code>, with the same definition of total.</p>
</details>
</fieldset>
</form>
<h2 id="status" class="result-status" role="status" tabindex="-1"></h2>
<section id="results" hidden aria-label="Comparison results">
<p id="metadata" class="meta"></p>
<p id="replay-note" class="replay-note" hidden></p>
<div class="counts">
<div class="metric"><b id="missing"></b><span>Missing from report</span></div>
<div class="metric"><b id="extra"></b><span>Extra in report</span></div>
<div class="metric"><b id="duplicates"></b><span>Repeated IDs</span></div>
</div>
<p id="amount-summary" class="meta" hidden></p>
<div id="evidence" hidden>
<div class="panel-head"><h2>Where to look</h2><button id="download" class="secondary" type="button">Download CSV</button></div>
<p id="shown" class="meta"></p>
<div class="table-wrap" role="region" aria-label="Findings table" tabindex="0"><table><thead><tr><th scope="col">Finding</th><th scope="col">Order ID</th><th scope="col">File</th><th scope="col">CSV lines</th></tr></thead><tbody id="rows"></tbody></table></div>
</div>
<p id="comparison-limit" class="hint"></p>
</section>
</section>
<div class="tools">
<details id="daily-panel">
<summary>Daily shop check</summary>
<div class="tool-body">
<p class="hint">Check which shops sent a file for a particular sales date.</p>
<form id="daily-form">
<fieldset id="daily-controls" aria-label="Daily shop check inputs">
<div class="inputs">
<div><label for="daily-shops">Expected shop IDs (one per line)</label>
<textarea id="daily-shops" rows="3" maxlength="1100" required placeholder="Ameerpet&#10;Madhapur&#10;Kukatpally"></textarea>
<label for="daily-zero">Confirmed zero-sales shops (optional)</label>
<textarea id="daily-zero" rows="2" maxlength="1100" aria-describedby="daily-zero-help"></textarea>
<p class="hint" id="daily-zero-help">One per line. Leave blank if unsure. Do not add shops with a CSV.</p></div>
<div><label for="daily-date">Sales date</label><input type="date" id="daily-date" required>
<label for="daily-files">Received CSVs</label><input type="file" id="daily-files" accept=".csv,text/csv" multiple aria-describedby="daily-file-help">
<p class="hint" id="daily-file-help">One CSV per shop with <code>store_id</code> and <code>order_date</code> (YYYY-MM-DD). Up to 16 files, 2 MiB each and 4 MiB total.</p></div>
</div>
<div class="actions"><button type="submit" id="daily-run">Check shop files</button>
<button class="secondary" type="button" id="daily-sample">Try shop sample</button>
<button class="secondary" type="button" id="daily-corrected" hidden>Add the missing sample file</button></div>
<p class="hint file-limit">The browser remembers shop IDs, not files.</p>
</fieldset>
</form>
<p id="daily-status" class="result-status" role="status"></p>
<div id="daily-result" hidden>
<p id="daily-summary" class="meta"></p>
<div class="table-wrap"><table><thead><tr><th scope="col">Shop</th><th scope="col">Result</th></tr></thead><tbody id="daily-rows"></tbody></table></div>
<ul id="daily-issues" class="daily-issues" hidden></ul>
<p class="hint file-limit">This checks shop coverage, not order IDs or totals.</p>
</div>
</div>
</details>
<details id="sample-panel">
<summary>More sample checks</summary>
<div class="tool-body samples"><!-- REPLAY_CARDS --></div>
</details>
</div>
</main><script>
const el = id => document.getElementById(id);
const maxBytes = 2 * 1024 * 1024;
const replayButtons = Array.from(document.querySelectorAll('button[data-replay]'));
let downloadCsv = null;
const dailyShopKey = 'export-replay.expected-shops.v1';
const today = new Date();
el('daily-date').value = [today.getFullYear(), today.getMonth() + 1, today.getDate()]
  .map(n => String(n).padStart(2, '0')).join('-');
try { el('daily-shops').value = localStorage.getItem(dailyShopKey) || ''; } catch {}
function hideDailyResult() {
  el('daily-result').hidden = true;
  el('daily-rows').replaceChildren();
  el('daily-issues').replaceChildren();
  el('daily-corrected').hidden = true;
}
function showDailyResult(result) {
  const status = el('daily-status');
  status.className = 'result-status' + (result.all_accounted ? '' : ' hold');
  status.textContent = result.all_accounted ? 'All expected shops accounted for' : 'Hold the report: shop check incomplete';
  el('daily-summary').textContent = (result.sample ? 'Synthetic sample · ' : '') +
    result.day + ' · ' + result.accounted + ' of ' + result.shops.length + ' shops accounted for';
  const body = el('daily-rows');
  for (const shop of result.shops) {
    const row = body.insertRow();
    row.insertCell().textContent = shop.shop;
    const names = shop.files.map(file => file.name + ' (' + file.rows + ' data rows)').join(', ');
    const detail = {
      received:'Received: ' + names,
      zero:'Zero sales confirmed by you (no CSV)',
      missing:'No valid file or zero-sales confirmation',
      conflict: (shop.zero_confirmed ? 'Zero-sales confirmation conflicts with the CSV: ' : 'More than one CSV: ') + names
    };
    row.insertCell().textContent = detail[shop.state];
  }
  const issues = el('daily-issues');
  issues.hidden = !result.issues.length;
  for (const issue of result.issues) {
    const item = document.createElement('li');
    item.textContent = issue.file + ': ' + issue.reason;
    issues.append(item);
  }
  el('daily-corrected').hidden = result.sample !== 'missing';
  el('daily-result').hidden = false;
}
async function dailyPayload() {
  const selected = Array.from(el('daily-files').files);
  if (selected.length > 16 || selected.some(file => file.size > maxBytes) ||
      selected.reduce((total, file) => total + file.size, 0) > 2 * maxBytes) {
    throw Error('Use up to 16 files, 2 MiB each and 4 MiB in total.');
  }
  const files = [];
  for (const file of selected) {
    let text;
    try { text = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer()); }
    catch { throw Error('Could not read ' + file.name + ' as UTF-8. Re-save it as CSV UTF-8.'); }
    files.push({name:file.name, text});
  }
  const list = id => el(id).value.split(/\r?\n/).map(value => value.trim()).filter(Boolean);
  return {day:el('daily-date').value, expected:list('daily-shops'), zero:list('daily-zero'), files};
}
async function runDaily(sample) {
  const controls = el('daily-controls');
  const status = el('daily-status');
  controls.disabled = true;
  hideDailyResult();
  status.className = 'result-status';
  status.textContent = 'Checking shop files…';
  try {
    const payload = sample ? {sample} : await dailyPayload();
    const response = await fetch('/arrivals', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Could not check these shop files.');
    showDailyResult(result);
    if (!sample) {
      try { localStorage.setItem(dailyShopKey, payload.expected.join('\n')); } catch {}
    }
  } catch (error) {
    status.className = 'result-status hold';
    status.textContent = error.message || 'Could not check these shop files.';
  } finally { controls.disabled = false; }
}
el('daily-form').addEventListener('submit', event => { event.preventDefault(); runDaily(null); });
el('daily-form').addEventListener('input', () => {
  if (!el('daily-result').hidden) {
    hideDailyResult();
    el('daily-status').className = 'result-status';
    el('daily-status').textContent = 'Inputs changed. Check again for a fresh result.';
  }
});
el('daily-sample').addEventListener('click', () => runDaily('missing'));
el('daily-corrected').addEventListener('click', () => runDaily('complete'));
async function readFile(role) {
  const file = el(role).files[0];
  const limits = el('comparison').dataset;
  if (!file || file.size > Number(limits.maxFile)) {
    throw Error('Choose a ' + role + ' CSV no larger than ' + limits.maxMib + ' MiB.');
  }
  let text;
  try { text = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer()); }
  catch { throw Error('Could not read ' + file.name + ' as UTF-8. Re-save it as CSV UTF-8.'); }
  return {name:file.name, column:el(role + '-key').value, text};
}
function show(result, sourceName, reportName) {
  const count = result.finding_count;
  const amounts = result.amount_check;
  const human = n => n.toLocaleString('en-US');
  el('status').textContent = count ? human(count) + (count === 1 ? ' finding' : ' findings') + ' to review' :
    (!result.source_rows && !result.report_rows ? 'No order rows in either file' :
      amounts ? 'Checked IDs and amounts match' : 'Order IDs match');
  const amountSummary = el('amount-summary');
  amountSummary.hidden = !amounts;
  amountSummary.textContent = amounts ? 'Amount changes: ' + amounts.changed + ' · Amounts compared: ' +
    amounts.compared + ' · Uncheckable pairs: ' + amounts.uncheckable + ' · Repeated IDs skipped: ' +
    amounts.skipped_repeated : '';
  el('comparison-limit').textContent = amounts ?
    'Amounts need one row per order and the same valid date. Status, date coverage, and orders missing from both files aren’t checked.' :
    'IDs only. Amounts, dates, and orders missing from both files aren’t checked.';
  const replay = result.replay;
  el('metadata').textContent = (replay ? 'Sample: ' + replay.title + ' · ' : '') +
    'Source: ' + sourceName + ' (' + human(result.source_rows) + ' rows) · Report: ' + reportName + ' (' + human(result.report_rows) + ' rows)';
  const replayNote = el('replay-note');
  replayNote.hidden = !replay;
  replayNote.className = 'replay-note' + (replay && !replay.matches_expected ? ' error' : '');
  replayNote.textContent = replay ? (replay.matches_expected ?
    '' : 'Sample did not match its expected findings. ') + replay.note : '';
  for (const key of ['missing','extra','duplicates']) el(key).textContent = human(result[key]);
  const rows = el('rows');
  rows.replaceChildren();
  for (const [index, item] of result.findings.entries()) {
    const row = rows.insertRow();
    const lines = item.file === 'Both' ? 'Source ' + item.lines[0] + ' · Report ' + item.lines[1] :
      item.lines.join(', ') + (item.row_count > item.lines.length ? ' and more' : '');
    const kindCell = row.insertCell();
    kindCell.textContent = item.kind;
    if (item.detail) {
      const detail = document.createElement('div');
      detail.className = 'meta';
      detail.textContent = item.detail;
      kindCell.append(detail);
    }
    for (const value of [item.id, item.file]) row.insertCell().textContent = value;
    const lineCell = row.insertCell();
    const lineText = document.createElement('div');
    lineText.textContent = lines;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'inspect-toggle';
    button.textContent = 'Inspect rows';
    button.setAttribute('aria-label', 'Inspect rows: ' + item.kind + ' order ' + item.id + ' (' + item.file + ')');
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-controls', 'proof-' + index);
    lineCell.append(lineText, button);

    const proof = rows.insertRow();
    proof.id = 'proof-' + index;
    proof.className = 'proof-row';
    proof.hidden = true;
    const proofCell = proof.insertCell();
    proofCell.colSpan = 4;
    button.addEventListener('click', () => {
      const opening = proof.hidden;
      if (opening && !proofCell.firstChild) proofCell.append(makeProof(item.evidence));
      proof.hidden = !opening;
      button.setAttribute('aria-expanded', String(opening));
      button.textContent = opening ? 'Hide rows' : 'Inspect rows';
      button.setAttribute('aria-label', button.textContent + ': ' + item.kind + ' order ' + item.id + ' (' + item.file + ')');
    });
  }
  el('shown').textContent = result.findings.length < count ?
    'Showing ' + human(result.findings.length) + ' of ' + human(count) + '. Download the CSV for all findings.' :
    'Lines include the header. Repeated IDs are counted per file.';
  el('evidence').hidden = !count;
  downloadCsv = count ? result.findings_csv : null;
  el('download').disabled = !downloadCsv;
  el('results').hidden = false;
}
function makeProof(evidence) {
  const grid = document.createElement('div');
  grid.className = 'proof-grid';
  const put = (parent, tag, value, className = '') => {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = value;
    parent.append(node);
    return node;
  };
  for (const file of evidence) {
    const column = document.createElement('div');
    column.className = 'proof-file';
    grid.append(column);
    put(column, 'h3', file.role + ': ' + file.file_name);
    if (!file.row_count) {
      put(column, 'p', 'No matching order ID in this file.', 'meta');
      continue;
    }
    for (const row of file.rows) {
      const label = row.start === row.end ? 'Line ' + row.start : 'Lines ' + row.start + '–' + row.end;
      put(column, 'p', label, 'meta');
      put(column, 'pre', row.text);
      if (row.truncated) put(column, 'p', 'Preview shortened. Open the original CSV for the full row.', 'meta proof-limit');
    }
    if (file.row_count > file.rows.length) {
      put(column, 'p', 'Showing ' + file.rows.length + ' of ' + file.row_count +
        ' matching rows. Open the original CSV for the rest.', 'meta proof-limit');
    }
  }
  return grid;
}
async function compare(caseId) {
  const controls = el('compare-controls');
  controls.disabled = true;
  el('run').textContent = 'Comparing…';
  for (const button of replayButtons) button.disabled = true;
  downloadCsv = null;
  el('results').hidden = true;
  el('rows').replaceChildren();
  el('status').className = 'result-status';
  el('status').textContent = 'Comparing…';
  try {
    const payload = caseId ? {case:caseId} : {source:await readFile('source'), report:await readFile('report'),
      compare_amounts:el('compare-amounts').checked};
    const response = await fetch('/compare', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Unable to compare these files.');
    show(result, result.replay ? result.replay.source_name : payload.source.name,
      result.replay ? result.replay.report_name : payload.report.name);
  } catch (error) {
    el('status').className = 'result-status error';
    el('status').textContent = error.message || 'Comparison failed.';
  } finally {
    controls.disabled = false;
    el('run').textContent = 'Compare files';
    for (const button of replayButtons) button.disabled = false;
    el('status').focus();
  }
}
el('comparison').addEventListener('submit', event => { event.preventDefault(); compare(false); });
for (const id of ['source-key', 'report-key']) {
  el(id).addEventListener('invalid', () => { el('compare-options').open = true; });
}
el('comparison').addEventListener('input', () => {
  if (!el('results').hidden) {
    downloadCsv = null;
    el('results').hidden = true;
    el('rows').replaceChildren();
    el('status').textContent = 'Files or options changed. Compare again.';
  } else if (el('status').classList.contains('error')) {
    el('status').className = 'result-status';
    el('status').textContent = '';
  }
});
for (const button of replayButtons) button.addEventListener('click', () => compare(button.dataset.replay));
el('download').addEventListener('click', () => {
  if (!downloadCsv) return;
  const download = document.createElement('a');
  const url = URL.createObjectURL(new Blob(['\uFEFF', downloadCsv], {type:'text/csv;charset=utf-8'}));
  download.href = url;
  download.download = 'export-replay-findings.csv';
  document.body.append(download);
  download.click();
  download.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
</script></body></html>"""
PAGE = (PAGE.replace("<!-- REPLAY_CARDS -->", render_replay_cards())
        .replace("__COMPARE_FILE_BYTES__", str(MAX_COMPARE_FILE))
        .replace("__COMPARE_FILE_MIB__", str(MAX_COMPARE_FILE // MIB))
        .replace("__COMPARE_ROWS__", f"{MAX_COMPARE_ROWS:,}"))


class App(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def reply(self, status, body, mime="application/json; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def allowed_host(self):
        return self.headers.get("Host") == f"{HOST}:{self.server.server_port}"

    def do_GET(self):
        if not self.allowed_host():
            self.reply(403, '{"error":"Use the local address shown in PowerShell."}')
        elif self.path == "/":
            self.reply(200, PAGE, "text/html; charset=utf-8")
        else:
            self.reply(404, '{"error":"Page not found."}')

    def do_POST(self):
        local = f"http://{HOST}:{self.server.server_port}"
        if not self.allowed_host() or self.headers.get("Origin") not in (None, local):
            self.reply(403, '{"error":"Only local requests are accepted."}')
            return
        if self.path not in ("/compare", "/arrivals"):
            self.reply(404, '{"error":"Page not found."}')
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415, '{"error":"Expected a comparison request from the app."}')
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= (MAX_ARRIVAL_REQUEST if self.path == "/arrivals" else MAX_REQUEST):
                self.reply(413, '{"error":"The request is empty or too large."}')
                return
            request = json.loads(self.rfile.read(size).decode("utf-8"))
            if self.path == "/arrivals":
                result = check_arrivals(request)
            elif isinstance(request, dict) and "case" in request:
                result = run_replay_case(request["case"])
            elif isinstance(request, dict) and request.get("demo") is True:
                result = run_replay_case("sample")
            else:
                result = compare_files(request)
            self.reply(200, json.dumps(result))
        except (UnicodeError, json.JSONDecodeError):
            self.reply(400, '{"error":"Could not read the comparison request."}')
        except ValueError as error:
            self.reply(400, json.dumps({"error": str(error)}))


if __name__ == "__main__":
    try:
        with ThreadingHTTPServer((HOST, PORT), App) as server:
            print(f"Export Replay is ready. Open {URL} in your browser.", flush=True)
            print("Keep this window open. Press Ctrl+C to stop.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nExport Replay stopped.")
    except OSError as error:
        raise SystemExit(f"Could not start Export Replay on {URL}: {error}") from None

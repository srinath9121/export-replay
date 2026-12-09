"""Export Replay: run with python export_replay_app.py, then open the local URL."""
import csv
import io
import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}"
MAX_FILE = 2 * 1024 * 1024
MAX_REQUEST = 6 * MAX_FILE * 2 + 4096
MAX_ROWS = 25_000
MAX_DISPLAY = 500
MAX_PREVIEW_ROWS = 6
MAX_PREVIEW_CHARS = 1200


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



def benchmark_replay():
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
}


def read_orders(file, role):
    """Return exact IDs with their physical CSV line ranges, plus the original text."""
    if not isinstance(file, dict):
        raise ValueError(f"Choose a {role.lower()} CSV.")
    raw, column, name = (file.get(key) for key in ("text", "column", "name"))
    if not all(isinstance(value, str) for value in (raw, column, name)):
        raise ValueError(f"{role}: choose a CSV and specify its ID column.")
    label = f"{role} ({name[:150]})"
    if len(raw.encode("utf-8")) > MAX_FILE:
        raise ValueError(f"{label}: the file exceeds the 2 MiB limit.")
    if not column or len(column) > 100:
        raise ValueError(f"{label}: enter the exact ID column name.")
    raw = raw.removeprefix("\ufeff")
    reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
    try:
        header = next(reader, [])
        if header.count(column) != 1:
            raise ValueError(f"{label}: expected one column named {column!r}.")
        index = header.index(column)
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
            if len(orders) > MAX_ROWS:
                raise ValueError(f"{label}: use no more than 25,000 data rows.")
        return orders, raw
    except csv.Error as error:
        raise ValueError(f"{label}: could not read CSV near line {reader.line_num}.") from error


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
        writer.writerow((
            item["kind"], spreadsheet_text(item["id"]), item["file"],
            spreadsheet_text(file_names[item["file"]]),
            "; ".join(str(line) for line in item["lines"]),
        ))
    return output.getvalue()


def compare_files(payload):
    """Validate both files, then run the comparison against in-memory SQLite."""
    if not isinstance(payload, dict):
        raise ValueError("Choose two CSV files.")
    source, source_text = read_orders(payload.get("source"), "Source")
    report, report_text = read_orders(payload.get("report"), "Report")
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
    inputs, expected = (benchmark_replay() if case_id == "benchmark"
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


def render_replay_cards():
    cards = []
    for case_id in ("equal-counts", "benchmark"):
        case = REPLAY_CASES[case_id]
        sourced = "reference_url" in case
        provenance = case.get("provenance", "Inspired by a documented incident")
        source_link = (
            f'<a href="{escape(case["reference_url"])}" target="_blank" '
            f'rel="noopener noreferrer">{escape(case["reference_label"])}</a>'
            if sourced else ""
        )
        expected_labels = {"Missing": "missing", "Extra": "extra", "Duplicate": "repeated"}
        expected = case.get("expected_summary") or " · ".join(
            f"{order_id} {expected_labels[kind]}" for kind, order_id, _, _ in case["expected"][2]
        )
        cards.append(f"""
<article class="case-card">
  <p class="case-tag">{escape(provenance)}</p>
  <h3>{escape(case["title"])}</h3>
  <dl>
    <dt>{"What happened" if sourced else "Background"}</dt>
    <dd>{escape(case["context"])}</dd>
    <dt>What we simulated</dt>
    <dd>{escape(case["simulation"])}</dd>
    <dt>Expected findings</dt>
    <dd class="expected">{escape(expected)}</dd>
  </dl>
  <div class="case-footer">
    <button id="{escape(case["button_id"])}" data-replay="{escape(case_id)}" class="secondary" type="button">{escape(case["button_text"])}</button>
    {source_link}
  </div>
</article>""")
    return "\n".join(cards)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Export Replay</title>
<style>
:root{color-scheme:light;--paper:#f4f5ef;--white:#fff;--ink:#192f29;--muted:#4e665e;--line:#cbd8cf;--brand:#145a46;--bad:#9c3826;--mono:Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:1000px;margin:auto;padding:32px 24px 56px}header{display:flex;justify-content:space-between;gap:12px;align-items:center;border-bottom:1px solid var(--line);padding-bottom:16px}
.brand{font-weight:800}.local{font:12px/1.4 var(--mono);letter-spacing:.06em;color:var(--brand);border:1px solid var(--line);border-radius:30px;padding:6px 11px}
.eyebrow{font:12px/1.3 var(--mono);letter-spacing:.12em;color:var(--brand);margin:34px 0 8px}
h1{font-size:clamp(32px,6vw,55px);line-height:1.05;letter-spacing:-.06em;margin:0 0 12px}h2{font-size:21px;margin:0 0 9px}
p{margin:0 0 14px}.lead,.hint,.meta{color:var(--muted)}.lead{max-width:66ch}
.grid,.counts{display:grid;gap:12px;grid-template-columns:repeat(2,minmax(0,1fr))}.counts{grid-template-columns:repeat(3,minmax(0,1fr));margin:14px 0}
fieldset,.metric,.panel{min-width:0;margin:0;border:1px solid var(--line);background:var(--white);border-radius:12px;padding:15px 17px}legend{padding:0 5px;font-weight:750}
label{display:block;font-weight:650;font-size:.85rem;margin:9px 0 4px}
input[type=text],input[type=file]{width:100%;font:inherit;font-size:.94rem;color:var(--ink)}input[type=text]{background:var(--paper);border:1px solid var(--line);border-radius:6px;padding:7px 9px}
.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:15px}button{cursor:pointer;border-radius:7px;padding:9px 14px;font:inherit;font-weight:700;border:1px solid var(--brand);background:var(--brand);color:white}
button.secondary{color:var(--brand);background:var(--white);border-color:var(--line)}button:disabled{opacity:.55;cursor:wait}
:focus-visible{outline:3px solid #b36516;outline-offset:3px}.hint,.meta{font-size:.84rem}.hint{margin:10px 0 0}
#status{margin:22px 0 0;font-weight:650}#status.error{color:var(--bad)}#results{margin-top:10px}.metric b{font-size:30px;display:block}.metric span{font-size:.9rem;color:var(--muted)}
.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left;font-size:.93rem}th,td{padding:8px 9px;border-bottom:1px solid var(--line);vertical-align:top}td:nth-child(2){font-family:var(--mono);overflow-wrap:anywhere}th{white-space:nowrap}tr:last-child td{border-bottom:0}
.panel-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px}.panel-head h2{margin:0}
.replay-note{font-size:.9rem;color:var(--brand);border-left:3px solid var(--brand);padding-left:10px}
.replay-note.error{color:var(--bad);border-color:var(--bad)}
.case-library{margin-top:26px;border-top:1px solid var(--line);padding-top:17px}
.case-card{min-width:0;display:flex;flex-direction:column;background:var(--white);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.case-tag{margin:0 0 5px;color:var(--brand);font:12px/1.3 var(--mono)}
.case-card h3{margin:0 0 7px;font-size:1.13rem}.case-card dl{margin:0 0 13px}
.case-card dt{font-weight:750;font-size:.82rem;margin-top:7px}.case-card dd{margin:0;color:var(--muted);font-size:.87rem}
.case-card dd.expected{color:var(--brand);font: .86rem/1.5 var(--mono)}
.case-footer{margin-top:auto;display:flex;flex-wrap:wrap;align-items:center;gap:12px}
.case-footer a{color:var(--brand);font-size:.88rem;text-underline-offset:3px}
.input-guide{margin:0 0 12px;padding:10px 13px;border-left:3px solid var(--brand);background:#e8f0e9;border-radius:0 7px 7px 0;font-size:.88rem}
.input-guide p{margin:0 0 4px}.input-guide p:last-child{margin:0;color:var(--muted)}
.inspect-toggle{white-space:nowrap;border:0;padding:0;background:transparent;color:var(--brand);text-decoration:underline;text-underline-offset:3px;font-size:.84rem}
.proof-row>td{background:var(--paper);padding:12px}
.proof-grid{display:grid;gap:12px;grid-template-columns:repeat(2,minmax(0,1fr))}
.proof-file{background:var(--white);border:1px solid var(--line);border-radius:7px;min-width:0;padding:10px;overflow-wrap:anywhere}
.proof-file h3,.proof-file p{margin:0 0 6px;font-size:.84rem}
.proof-file pre{font:.81rem/1.5 var(--mono);white-space:pre-wrap;overflow-wrap:anywhere;background:var(--paper);padding:6px 8px;margin:2px 0 8px}
.proof-file .proof-limit{margin:4px 0 8px}
@media(max-width:600px){.proof-grid{grid-template-columns:1fr}}
@media(max-width:600px){main{padding:20px 14px 38px}.grid{grid-template-columns:1fr}.metric{padding:9px}.metric b{font-size:23px}th,td{padding:7px 5px}}
</style></head>
<body><main>
<header><span class="brand">Export Replay</span><span class="local">LOCAL ONLY</span></header>
<div class="eyebrow">ORDER EXPORT AUDIT / V1</div>
<h1>Did every order make it?</h1>
<p class="lead">Compare an order-system export with the report it produced. See which IDs went missing, which were added, and which repeat.</p>
<form id="comparison">
<aside class="input-guide" aria-label="Before you compare">
<p><strong>Before you compare:</strong> Use CSVs for the same shop and date range, with one row per order in each file.</p>
<p>One row per item can repeat an order ID even when the export is correct. Use an order-level export instead. This app doesn't verify the shop or dates.</p>
</aside>
<div class="grid">
<fieldset><legend>01 · Source of record</legend><label for="source">Source CSV</label><input id="source" type="file" accept=".csv,text/csv" required>
<label for="source-key">Source ID column</label><input id="source-key" type="text" value="order_id" maxlength="100" required></fieldset>
<fieldset><legend>02 · Report to verify</legend><label for="report">Report CSV</label><input id="report" type="file" accept=".csv,text/csv" required>
<label for="report-key">Report ID column</label><input id="report-key" type="text" value="order_id" maxlength="100" required></fieldset>
</div>
<div class="actions">
<button id="run" type="submit">Compare files</button>
</div>
<p class="hint">Use UTF-8 CSVs (up to 2 MiB and 25,000 rows each). Files are processed in memory on this computer and are not saved or sent online.</p>
</form>
<section class="case-library" aria-labelledby="case-library-title">
<h2 id="case-library-title">Replay library</h2>
<p class="meta">Run a case with synthetic files and check the result against its expected findings.</p>
<div class="grid"><!-- REPLAY_CARDS --></div>
</section>
<p id="status" role="status" aria-live="polite"></p>
<section id="results" hidden aria-label="Comparison results">
<p id="metadata" class="meta"></p>
<p id="replay-note" class="replay-note" hidden></p>
<div class="counts">
<div class="metric"><b id="missing"></b><span>Missing from report</span></div>
<div class="metric"><b id="extra"></b><span>Extra in report</span></div>
<div class="metric"><b id="duplicates"></b><span>Duplicate ID groups</span></div>
</div>
<div id="evidence" class="panel" hidden>
<div class="panel-head"><h2>Where to look</h2><button id="download" class="secondary" type="button">Download findings (.csv)</button></div>
<p id="shown" class="meta"></p>
<div class="table-wrap"><table><thead><tr><th scope="col">Finding</th><th scope="col">Order ID</th><th scope="col">File</th><th scope="col">CSV line(s)</th></tr></thead><tbody id="rows"></tbody></table></div>
</div>
<p class="hint">Only IDs are compared, as written. A match does not verify amounts, dates, or whether both exports missed the same orders.</p>
</section>
</main><script>
const el = id => document.getElementById(id);
const maxBytes = 2 * 1024 * 1024;
const replayButtons = Array.from(document.querySelectorAll('button[data-replay]'));
let downloadCsv = null;
async function readFile(role) {
  const file = el(role).files[0];
  if (!file || file.size > maxBytes) throw Error('Choose a ' + role + ' CSV no larger than 2 MiB.');
  let text;
  try { text = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer()); }
  catch { throw Error('Could not read ' + file.name + ' as UTF-8. Re-save it as CSV UTF-8.'); }
  return {name:file.name, column:el(role + '-key').value, text};
}
function show(result, sourceName, reportName) {
  const count = result.finding_count;
  el('status').textContent = count ? 'Differences found' :
    (!result.source_rows && !result.report_rows ? 'Both exports contain no order rows' : 'No order ID differences found');
  const replay = result.replay;
  el('metadata').textContent = (replay ? replay.title + ' · ' : '') +
    'Source: ' + sourceName + ' (' + result.source_rows + ' rows) · Report: ' + reportName + ' (' + result.report_rows + ' rows)';
  const replayNote = el('replay-note');
  replayNote.hidden = !replay;
  replayNote.className = 'replay-note' + (replay && !replay.matches_expected ? ' error' : '');
  replayNote.textContent = replay ? (replay.matches_expected ?
    'Replay matched the expected findings. ' : 'Replay did not match the expected findings. ') + replay.note : '';
  for (const key of ['missing','extra','duplicates']) el(key).textContent = result[key];
  const rows = el('rows');
  rows.replaceChildren();
  for (const [index, item] of result.findings.entries()) {
    const row = rows.insertRow();
    const lines = item.lines.join(', ') + (item.row_count > item.lines.length ? ' and more' : '');
    for (const value of [item.kind, item.id, item.file]) row.insertCell().textContent = value;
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
    'Showing the first ' + result.findings.length + ' of ' + count + ' findings. The download includes all of them.' :
    'Line numbers include the header. Inspect rows to see the original CSV records. Duplicate groups are counted separately in each file.';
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
  el('run').disabled = true;
  for (const button of replayButtons) button.disabled = true;
  for (const fieldset of el('comparison').querySelectorAll('fieldset')) fieldset.disabled = true;
  downloadCsv = null;
  el('results').hidden = true;
  el('rows').replaceChildren();
  el('status').className = '';
  el('status').textContent = 'Comparing…';
  try {
    const payload = caseId ? {case:caseId} : {source:await readFile('source'), report:await readFile('report')};
    const response = await fetch('/compare', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Unable to compare these files.');
    show(result, result.replay ? result.replay.source_name : payload.source.name,
      result.replay ? result.replay.report_name : payload.report.name);
  } catch (error) {
    el('status').className = 'error';
    el('status').textContent = error.message || 'Comparison failed.';
  } finally {
    el('run').disabled = false;
    for (const button of replayButtons) button.disabled = false;
    for (const fieldset of el('comparison').querySelectorAll('fieldset')) fieldset.disabled = false;
  }
}
el('comparison').addEventListener('submit', event => { event.preventDefault(); compare(false); });
el('comparison').addEventListener('input', () => {
  if (!el('results').hidden) {
    downloadCsv = null;
    el('results').hidden = true;
    el('rows').replaceChildren();
    el('status').textContent = 'Input changed. Compare again for fresh results.';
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
</script></body></html>""".replace("<!-- REPLAY_CARDS -->", render_replay_cards())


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
        if self.path != "/compare":
            self.reply(404, '{"error":"Page not found."}')
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415, '{"error":"Expected a comparison request from the app."}')
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_REQUEST:
                self.reply(413, '{"error":"The request is empty or too large."}')
                return
            request = json.loads(self.rfile.read(size).decode("utf-8"))
            if isinstance(request, dict) and "case" in request:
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

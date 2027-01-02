"""Optional browser stress regression using synthetic, independently checked invoices."""
import csv
import json
import os
import random
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1].parent
HTML = ROOT / "vercel-demo/public/workbench-preview.html"
URL = "http://127.0.0.1:8767/workbench-preview.html"
POLICY = {h["key"]: h["value"] for rule in json.loads((ROOT / "vercel.json").read_text())["headers"]
          if rule["source"] == "/workbench-preview.html" for h in rule["headers"]}
expect.set_options(timeout=60_000)


def row(i, change=0, date=None):
    amount = 9999 if 1001 <= i <= 1025 else 12345 + (7919 * i) % 1_000_000
    return (f"INV-{i:06d}", date or f"2026-12-{i % 28 + 1:02d}", amount + change)


def make_book(path, rows, headers):
    wb = Workbook(write_only=True)
    sheet = wb.create_sheet("Invoices")
    sheet.append(headers)
    for identity, date, paise in rows:
        if 1001 <= int(identity.split("-")[1]) <= 1025:
            v = WriteOnlyCell(sheet, value=99.99)
            v.number_format = "0.00"
        else:
            v = f"{paise // 100}.{paise % 100:02d}"
        sheet.append([identity, date, v])
    wb.save(path)


def expected_findings(original, report):
    def group(rows):
        found = defaultdict(list)
        for line, (identity, date, paise) in enumerate(rows, 2):
            found[identity].append((line, date, paise))
        return found

    source, revised = group(original), group(report)
    expected = {}
    for identity in source.keys() | revised.keys():
        a, b = source.get(identity, []), revised.get(identity, [])
        if not b:
            kind = "Missing"
        elif not a:
            kind = "Extra"
        elif len(a) != 1 or len(b) != 1:
            kind = "Duplicate"
        elif a[0][1] != b[0][1]:
            kind = "Amount not checked"
        elif a[0][2] != b[0][2]:
            kind = "Amount changed"
        else:
            continue
        expected[identity] = (
            kind, ";".join(str(x[0]) for x in a), ";".join(str(x[0]) for x in b),
            sum(x[2] for x in b) - sum(x[2] for x in a),
        )
    return expected


def check_export(rows, expected):
    assert len(rows) == len(expected)
    actual = {}
    for r in rows:
        assert r["record_id"] not in actual
        assert r["original_sheet"] == r["report_sheet"] == "Invoices"
        actual[r["record_id"]] = (
            r["finding"], str(r["original_lines"] or ""), str(r["report_lines"] or ""),
            int(r["difference_paise"]),
        )
    assert actual == expected


def download(page, selector, path):
    with page.expect_download(timeout=60_000) as event:
        page.locator(selector).click()
    event.value.save_as(path)


def exercise(browser, directory):
    n = 50_000
    original = [row(i) for i in range(1, n + 1)]
    report = [row(i, (1 if i % 2 else -1) if 451 <= i <= 750 else 0,
                  "2027-01-01" if 751 <= i <= 770 else None) for i in range(301, n + 1)]
    report += [row(i) for i in range(301, 451)] + [row(i) for i in range(n + 1, n + 151)]
    random.Random(31).shuffle(report)
    assert len(original) == len(report) == n
    expected = expected_findings(original, report)
    assert Counter(f[0] for f in expected.values()) == {
        "Missing": 300, "Extra": 150, "Duplicate": 150, "Amount changed": 300, "Amount not checked": 20,
    }
    delta = sum(r[2] for r in report) - sum(r[2] for r in original)
    assert delta == 8677500
    a, b = directory / "original.xlsx", directory / "report.xlsx"
    make_book(a, original, ["invoice_id", "invoice_date", "invoice_amount"])
    make_book(b, report, ["reference", "date", "amount"])
    page = browser.new_page(viewport={"width": 375, "height": 844}, has_touch=True, is_mobile=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def serve(route):
        if route.request.url == URL and route.request.is_navigation_request():
            route.fulfill(path=HTML, headers=POLICY, content_type="text/html")
        else:
            errors.append(route.request.url)
            route.abort()

    page.route("**/*", serve)
    page.goto(URL + "#workspace")
    loc = page.locator
    start = time.monotonic()
    loc("#original-file").set_input_files(str(a))
    loc("#report-file").set_input_files(str(b))
    expect(loc("#mapping")).to_be_visible()
    intake = time.monotonic() - start
    loc("#shared-basis").select_option("gross")
    loc("#confirm-map").check()
    start = time.monotonic()
    loc("#run").click()
    expect(loc("#precision-review")).to_be_visible()
    preparation = time.monotonic() - start
    expect(loc("#precision-page-info")).to_have_text("1–5 of 50")
    for i in range(10):
        proposed = loc("#precision-preview .precision-values > div:last-child b").first
        assert proposed.inner_text() == "99.99"
        box = proposed.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 375
        if i < 9:
            loc("#precision-next").click()
    expect(loc("#precision-page-info")).to_have_text("46–50 of 50")
    expect(loc("#precision-next")).to_be_disabled()
    loc("#precision-prev").click()
    expect(loc("#precision-page-info")).to_have_text("41–45 of 50")
    if os.getenv("SCREENSHOTS"):
        page.screenshot(path=Path(os.environ["SCREENSHOTS"]) / "precision-cards-375.png")
    start = time.monotonic()
    loc("#precision-approve").click()
    expect(loc("#results")).to_be_visible()
    approval = time.monotonic() - start
    expect(loc("#finding-count")).to_have_text("920")
    expect(loc("#delta-total")).to_have_text("₹86,775.00")
    loc("#download-summary").click()
    download(page, "#download-top", directory / "findings.csv")
    with (directory / "findings.csv").open(encoding="utf-8-sig") as fp:
        check_export(list(csv.DictReader(fp)), expected)
    loc("#download-summary").click()
    download(page, "#download-top-xlsx", directory / "findings.xlsx")
    with_report = load_workbook(directory / "findings.xlsx", read_only=True, data_only=False)
    summary = dict(with_report["Summary"].values)
    assert int(summary["Net difference (paise)"]) == delta
    assert int(summary["Approved amount adjustments"]) == 50
    assert len(list(with_report["Amount adjustments"].values)) == 51
    data = list(with_report["Findings"].values)
    check_export([dict(zip(data[0], r)) for r in data[1:]], expected)
    assert all(c.data_type != "f" for sheet in with_report for r in sheet for c in r)
    with_report.close()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"100,000 rows / 920 exact findings / 50 adjustments / exact exports. Intake {intake:.2f}s, preparation {preparation:.2f}s, approval {approval:.2f}s", flush=True)

    # Actual valid compressed workbook exceeding an expanded internal part.
    wide = directory / "wide.xlsx"
    wb = Workbook(write_only=True)
    sheet = wb.create_sheet("Invoices")
    sheet.append(["invoice_id", "invoice_date", "invoice_amount"] + [f"field_{j}" for j in range(3, 12)])
    for i in range(n):
        sheet.append([f"INV{i:06d}", "2026-12-01", "100.25"] +
                     [f"Description for record {i:06d} column {j:02d}, reference X{(i * 7919 + j * 13) % 100000:05d}"
                      for j in range(3, 12)])
    wb.save(wide)
    with zipfile.ZipFile(wide) as archive:
        assert wide.stat().st_size < 5_000_000
        assert max(info.file_size for info in archive.infolist()) > 16_000_000
    loc("#restart").click()
    loc("#original-file").set_input_files(str(wide))
    expect(loc("#original-meta")).to_contain_text("larger than 16 MB")
    expect(loc("#run")).to_be_disabled()
    # Selecting a second file cannot hide the first file's explanation.
    loc("#report-file").set_input_files(str(b))
    expect(loc("#report-meta")).to_contain_text("50,000 rows")
    expect(loc("#original-meta")).to_contain_text("larger than 16 MB")
    expect(loc("#run")).to_be_disabled()
    too_many = directory / "over-rows.xlsx"
    make_book(too_many, [row(i) for i in range(1, n + 2)], ["invoice_id", "invoice_date", "invoice_amount"])
    loc("#original-file").set_input_files(str(too_many))
    expect(loc("#original-meta")).to_contain_text("50,001 data rows; the limit is 50,000")
    expect(loc("#run")).to_be_disabled()
    print(f"Valid {wide.stat().st_size:,}-byte wide workbook and 50,001 rows rejected with precise reasons.", flush=True)
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        exercise(browser, Path(tmp))
        browser.close()

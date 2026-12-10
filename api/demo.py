"""Run the shared Python checks on predefined fictional inputs only."""
import csv
import io
import json
from decimal import Decimal
from http.server import BaseHTTPRequestHandler

from export_replay_app import amount, check_arrivals, compare_files, dumps, run_replay_case


MEDIUM_SOURCE = "source-240.csv"
MEDIUM_REPORT = "report-240.csv"
MEDIUM_SHOPS = ("Ameerpet", "Madhapur", "Gachibowli", "Kukatpally")
MEDIUM_DAY = "2026-12-08"


def medium_fixture():
    """Build fictional snapshots whose row counts and subtotals agree."""
    source, report = [], []
    for n in range(1, 241):
        cents = {47: 69900, 48: 69900, 131: 127950, 132: 127950, 224: 44525}.get(
            n, 17900 + (n * 3797 + n * n * 13) % 232000,
        )
        shop = MEDIUM_SHOPS[(n - 1) // 60]
        row = (f"ORD-{n:04d}", shop, MEDIUM_DAY, amount(cents), "completed")
        source.append(row)
        if n in (47, 132):
            continue
        if n == 224:
            report.append(("ORD-0241", *row[1:]))
        else:
            report.append(row)
            if n in (48, 131):
                report.append(row)
    return {MEDIUM_SOURCE: dumps(source), MEDIUM_REPORT: dumps(report)}


def medium_replay():
    files = medium_fixture()
    payload = {role: {"name": name, "column": "order_id", "text": files[name].decode("utf-8")}
               for role, name in (("source", MEDIUM_SOURCE), ("report", MEDIUM_REPORT))}
    result = compare_files(payload)
    totals = {}
    shop_totals = {}
    for role, entry in payload.items():
        by_shop = {}
        for row in csv.DictReader(io.StringIO(entry["text"])):
            shop = row["store_id"]
            by_shop[shop] = by_shop.get(shop, 0) + int(Decimal(row["order_total_inr"]) * 100)
        totals[role] = sum(by_shop.values())
        shop_totals[role] = by_shop
    result["totals_paise"] = totals
    result["shop_totals_match"] = shop_totals["source"] == shop_totals["report"]
    return result



def run_sample(sample):
    if sample == "medium-orders":
        return medium_replay()
    if sample == "amount-benchmark":
        return run_replay_case("benchmark-amounts")
    if sample in ("shops-missing", "shops-complete"):
        return check_arrivals({"sample": "missing" if sample == "shops-missing" else "complete"})
    if sample == "equal-total":
        return run_replay_case("equal-counts")
    raise ValueError("Choose one of the available fictional samples.")


class handler(BaseHTTPRequestHandler):
    def reply(self, status, result):
        body = json.dumps(result).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/demo":
            self.reply(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415, {"error": "The demo accepts a sample name, not a file."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256:
                raise ValueError("Send one sample name only.")
            request = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(request, dict) or set(request) != {"sample"} or not isinstance(request["sample"], str):
                raise ValueError("The demo accepts a sample name, not a file.")
            self.reply(200, run_sample(request["sample"]))
        except (UnicodeError, json.JSONDecodeError):
            self.reply(400, {"error": "Could not read the sample request."})
        except ValueError as error:
            self.reply(400, {"error": str(error)})

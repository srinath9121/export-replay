"""Regression tests for the same HTTP entry point used by the demo."""
import csv
import importlib.util
import io
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen


path = Path(__file__).resolve().parent / "vercel-demo" / "preview.py"
spec = importlib.util.spec_from_file_location("demo_preview", path)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), preview.PreviewHandler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def call(self, body):
        request = Request(self.base + "/api/demo", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=5) as result:
            return json.load(result)

    def test_arrival_before_and_after(self):
        first = self.call({"sample": "shops-missing"})
        self.assertEqual(first["accounted"], 3)
        self.assertFalse(first["all_accounted"])
        self.assertEqual([x["shop"] for x in first["shops"] if x["state"] == "missing"], ["Kukatpally"])
        second = self.call({"sample": "shops-complete"})
        self.assertTrue(second["all_accounted"])
        self.assertEqual(second["accounted"], 4)

    def test_equal_total_does_not_hide_duplicate(self):
        result = self.call({"sample": "equal-total"})
        self.assertEqual([(row["kind"], row["id"]) for row in result["findings"]],
                         [("Missing", "4103"), ("Duplicate", "4102")])
        self.assertTrue(result["replay"]["matches_expected"])
        self.assertEqual(result["findings"][1]["lines"], [3, 4])

    def test_compare_trap_verdicts_and_line_evidence(self):
        expected = {
            "equal-total": (330750, 330750, [("Missing", "4103"), ("Duplicate", "4102")]),
            "paisa-drift": (530666, 533166, [("Amount changed", "ORD-00511")]),
            "id-format": (200000, 200000, [("Missing", "#1042"), ("Extra", "1042")]),
        }
        for sample, (source, report, findings) in expected.items():
            with self.subTest(sample=sample):
                result = self.call({"sample": sample})
                self.assertEqual(result["totals_paise"], {"source": source, "report": report})
                self.assertEqual(result["net_paise"], report - source)
                self.assertEqual(result["finding_count"], len(findings))
                self.assertEqual([(f["kind"], f["id"]) for f in result["findings"]], findings)
                self.assertTrue(all(f["evidence"] for f in result["findings"]))
                self.assertTrue(all(row["start"] >= 2 for f in result["findings"]
                                    for entry in f["evidence"] for row in entry["rows"]))
                self.assertTrue(result["explanation"])
        drift = self.call({"sample": "paisa-drift"})["findings"][0]
        self.assertIn("+₹25.00", drift["detail"])
        self.assertIn("collapse distinct source IDs", self.call({"sample": "id-format"})["explanation"])

    def test_workbench_ledger_preserves_original_rows_and_totals(self):
        for sample in ("equal-total", "paisa-drift", "id-format"):
            with self.subTest(sample=sample):
                result = self.call({"sample": sample})
                for role in ("source", "report"):
                    records = [record for group in result["ledger"] for record in group[role]]
                    self.assertEqual(len(records), result[role + "_rows"])
                    self.assertEqual(sorted(record["line"] for record in records),
                                     list(range(2, 2 + len(records))))
                    self.assertEqual(sum(record["amount_paise"] for record in records),
                                     result["totals_paise"][role])
                self.assertTrue(all(f["id"] in {g["id"] for g in result["ledger"]}
                                    for f in result["findings"]))
        groups = {group["id"]: group for group in self.call({"sample": "equal-total"})["ledger"]}
        self.assertEqual(groups["4103"]["report"], [])
        self.assertEqual([r["line"] for r in groups["4102"]["report"]], [3, 4])
        self.assertEqual(groups["4101"]["source"][0]["amount_paise"], 125000)

    def test_compare_trap_rejects_client_data(self):
        for sample in ("equal-total", "paisa-drift", "id-format"):
            with self.subTest(sample=sample), self.assertRaises(HTTPError) as ctx:
                self.call({"sample": sample, "source": "private.csv"})
            self.assertEqual(ctx.exception.code, 400)

    def test_amount_replay_matches_all_six_and_shows_both_rows(self):
        with urlopen(self.base + "/", timeout=5) as response:
            body = response.read().decode()
        self.assertIn('id="amounts-run"', body)
        self.assertNotIn('type="file"', body)
        result = self.call({"sample": "amount-benchmark"})
        self.assertEqual((result["source_rows"], result["report_rows"]), (10_000, 10_000))
        self.assertTrue(result["replay"]["matches_expected"])
        self.assertEqual(result["amount_check"], {
            "compared": 9981, "changed": 6, "uncheckable": 0, "skipped_repeated": 7,
        })
        findings = [f for f in result["findings"] if f["kind"] == "Amount changed"]
        self.assertEqual(len(findings), 6)
        self.assertTrue(all(e["rows"][0]["text"].startswith(f["id"] + ",")
                            for f in findings for e in f["evidence"]))
        self.assertTrue(all(f["detail"].endswith("(+₹25.00)") for f in findings))

    def test_amount_endpoint_still_rejects_non_sample_input(self):
        for body in ({"sample": "amount-benchmark", "files": []},
                     {"sample": "amount-benchmark", "compare_amounts": True},
                     {"sample": "private-file"}):
            with self.subTest(body=body), self.assertRaises(HTTPError) as ctx:
                self.call(body)
            self.assertEqual(ctx.exception.code, 400)

    def test_does_not_accept_file_data(self):
        with self.assertRaises(HTTPError) as ctx:
            self.call({"sample": "equal-total", "files": []})
        self.assertEqual(ctx.exception.code, 400)
        for path in ("/source.csv", "/report.csv", "/benchmark-source.csv"):
            with self.assertRaises(HTTPError) as ctx:
                urlopen(self.base + path, timeout=5)
            self.assertEqual(ctx.exception.code, 404)

    def test_medium_sample_downloads_match_the_replay(self):
        from decimal import Decimal
        from api.demo import medium_fixture

        files = {}
        for name, expected in medium_fixture().items():
            with urlopen(self.base + "/samples/" + name, timeout=5) as response:
                self.assertEqual(response.read(), expected)
            files[name] = list(csv.DictReader(io.StringIO(expected.decode("utf-8"))))
            self.assertEqual(len(files[name]), 240)

        def total(rows):
            return sum(Decimal(row["order_total_inr"]) for row in rows)

        for shop in ("Ameerpet", "Madhapur", "Gachibowli", "Kukatpally"):
            source = [row for row in files["source-240.csv"] if row["store_id"] == shop]
            report = [row for row in files["report-240.csv"] if row["store_id"] == shop]
            self.assertEqual((len(source), len(report)), (60, 60))
            self.assertEqual(total(source), total(report))

        result = self.call({"sample": "medium-orders"})
        self.assertEqual((result["source_rows"], result["report_rows"]), (240, 240))
        self.assertEqual(result["finding_count"], 6)
        self.assertEqual({(row["kind"], row["id"]) for row in result["findings"]}, {
            ("Missing", "ORD-0047"), ("Missing", "ORD-0132"), ("Missing", "ORD-0224"),
            ("Duplicate", "ORD-0048"), ("Duplicate", "ORD-0131"), ("Extra", "ORD-0241"),
        })
        for role in ("source", "report"):
            self.assertEqual(result["totals_paise"][role], int(total(files[role + "-240.csv"]) * 100))
        self.assertTrue(result["shop_totals_match"])


    def test_buyer_flow_keeps_demo_sample_only(self):
        with urlopen(self.base + "/", timeout=5) as response:
            body = response.read().decode()
        self.assertIn('href="#orders">Try the Compare Check', body)
        self.assertLess(body.index('id="proof-heading"'), body.index('id="shops"'))
        self.assertEqual(body.count('href="#audit">Book a Sample Audit'), 2)
        self.assertEqual(body.count('>Book a Sample Audit'), 3)
        self.assertEqual(body.count('mailto:msrinath9700@gmail.com?subject=Export%20Replay'), 1)
        audit, footer = body.split('<footer>', 1)
        self.assertNotIn('Run it locally instead', audit)
        self.assertIn('Run it locally instead', footer)
        self.assertIn('GitHub &amp; local setup', footer)
        self.assertIn('Interactive sample in your browser. Real client CSV checks run offline in local memory.', body)
        self.assertIn('agree on secure file sharing and retention before sending sensitive files', body)
        self.assertEqual(body.count('class="privacy-note"'), 1)
        self.assertNotIn('fictional', body.lower())
        self.assertNotIn('91XXXXXXXXXX', body)
        self.assertIn('quoted after sample review', body)
        readme = (Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8")
        for token in ('₹1,499', '$39', 'From ₹4,999', '₹7,999–₹9,999',
                      '$149–$299', '48–72 hours', 'up to 5,000 rows per file'):
            self.assertIn(token, body)
            if token not in ("up to 5,000 rows per file",):
                self.assertNotIn(token, readme)
        self.assertNotIn('5,000 rows total', body)
        self.assertNotIn('5,000 rows total', readme)
        self.assertIn('not a tax-filing certification', readme)
        self.assertIn('Request an audit', readme)
        self.assertIn('SYNTHETIC BENCHMARK', body)
        self.assertIn('30 of 30 planted', body)
        self.assertIn('Four planted status changes are not supported', body)
        self.assertIn('Want this run on your real files?', body)
        self.assertIn('id="audit"', body)
        self.assertNotIn('type="file"', body)
        self.assertNotIn('class="mode"', body)
        self.assertNotIn('href="#audit"', body.split('id="orders"', 1)[1].split('</section>', 1)[0])
        self.assertIn('LIVE EXAMPLE / 4-ORDER SAMPLE', body)
        for control in ('orders-run', 'orders-paisa', 'orders-format', 'orders-verdict', 'orders-ledger', 'orders-ledger-rows'):
            self.assertIn(f'id="{control}"', body)
        self.assertIn('Compare before you approve.', body)
        self.assertIn('up to 50,000 rows per file', body)
        self.assertIn('up to 50,000 rows per file', readme.lower())
        self.assertNotIn('<iframe', body)
        self.assertNotIn('wa.me/', body)
        self.assertNotIn('under a second', body)
        self.assertIn('#reconciliation-support', readme)
        self.assertNotIn('Optional Monthly Check', readme)
        self.assertNotIn('₹2,499–₹4,999/month', readme)
        self.assertNotIn('$79–$149/month', readme)
        self.assertIn('prepare_csv.py example-source.csv example-report.csv --compare', readme)
        self.assertNotIn('YOUR-LOOM-VIDEO-ID', readme)
        self.assertNotIn('your-email@domain.com', readme)
        self.assertNotIn('wa.me/91XXXXXXXXXX', readme)
        self.assertIn('future, not implemented', readme)
        with urlopen(self.base + "/replay.js", timeout=5) as response:
            script = response.read().decode()
        self.assertIn('button.addEventListener("click", () => runOrders(sample))', script)
        self.assertIn('void runOrders();', script)
        self.assertIn('rows.firstElementChild.open = true', script)
        self.assertIn('void runShops(false);', script)

    def test_hero_total_matches_four_order_fixture(self):
        from decimal import Decimal

        with urlopen(self.base + "/", timeout=5) as response:
            body = response.read().decode()
        table = body.split('<table class="comparison-table">', 1)[1].split("</table>", 1)[0]
        sample = table.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
        self.assertEqual(sample.count("<tr>"), 4)
        self.assertNotIn('ORD-00511', table)
        result = self.call({"sample": "equal-total"})
        self.assertEqual([(f["kind"], f["id"]) for f in result["findings"]],
                         [("Missing", "4103"), ("Duplicate", "4102")])
        totals = []
        for name in ("example-source.csv", "example-report.csv"):
            with (Path(__file__).resolve().parent / name).open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 4)
            totals.append(sum(Decimal(row["order_total_inr"]) for row in rows))
        self.assertEqual(totals, [Decimal("3307.50"), Decimal("3307.50")])
        footer = table.split("<tfoot>", 1)[1].split("</tfoot>", 1)[0]
        self.assertIn("Grand total", footer)
        self.assertIn("2 hidden errors", footer)
        self.assertIn("₹0.00 net", footer)
        self.assertEqual(footer.count(f"₹{totals[0]:,.2f}"), 2)
        self.assertIn(f"₹{totals[1]-totals[0]:,.2f}", footer)

    def test_public_assets_are_served(self):
        for path, token in (("/", "Find missing orders"), ("/replay.js", "/api/demo"), ("/replay.css", ".shop-list")):
            with urlopen(self.base + path, timeout=5) as result:
                self.assertIn(token, result.read().decode("utf-8"))

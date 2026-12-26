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
        self.assertIn('href="#shops">Try the Sample Demo', body)
        self.assertIn('href="#audit">Book a Reconciliation Audit', body)
        self.assertLess(body.index('id="proof-heading"'), body.index('id="shops"'))
        self.assertIn('class="secondary-link" href="#audit">Request a Sample Audit', body)
        self.assertIn('Real checks run locally.', body)
        self.assertIn('Book an Audit', body)
        self.assertIn('Request a Sample Audit', body)
        self.assertIn('₹1,499', body)
        self.assertIn('₹4,999–₹9,999', body)
        self.assertIn('48–72 hours', body)
        self.assertIn('up to 5,000 rows total', body)
        self.assertNotIn('₹2,499–₹4,999', body)
        self.assertNotIn('91XXXXXXXXXX', body)
        self.assertIn('settlement rules require separate scope', body)
        readme = (Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8")
        for token in ('₹1,499', '$39', '₹4,999–₹9,999', '$149–$299', '48–72 hours'):
            self.assertIn(token, body)
            self.assertIn(token, readme)
        self.assertNotIn('₹5,999', readme)
        self.assertNotIn('₹2,499', readme)
        self.assertIn('30 of 30 planted', body)
        self.assertIn('Four planted status changes are not supported', body)
        self.assertIn('4103</th><td><span class="finding-badge issue">Missing</span></td><td>−₹799.00</td><td>₹799.00', body)
        self.assertIn('ORD-00511</th><td><span class="finding-badge issue">Amount changed</span></td><td>+₹25.00</td><td>₹5,306.66</td><td>₹5,331.66', body)
        self.assertIn('Separate 10,000-row amount sample', body)
        self.assertIn('Need this configured for your exact files?', body)
        self.assertIn('Client checks run offline', body)
        self.assertIn('id="audit"', body)
        self.assertIn('FICTIONAL SAMPLE', body)
        self.assertIn('mailto:msrinath9700@gmail.com?subject=Export%20Replay', body)
        self.assertIn('GitHub &amp; local setup', body)
        self.assertNotIn('type="file"', body)
        with urlopen(self.base + "/replay.js", timeout=5) as response:
            script = response.read().decode()
        self.assertIn('ordersRun.addEventListener("click", runOrders)', script)
        self.assertIn('void runOrders();', script)

    def test_public_assets_are_served(self):
        for path, token in (("/", "Find missing orders"), ("/replay.js", "/api/demo"), ("/replay.css", ".shop-list")):
            with urlopen(self.base + path, timeout=5) as result:
                self.assertIn(token, result.read().decode("utf-8"))

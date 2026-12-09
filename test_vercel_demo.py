"""Regression tests for the same HTTP entry point used by the demo."""
import importlib.util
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

    def test_does_not_accept_file_data(self):
        with self.assertRaises(HTTPError) as ctx:
            self.call({"sample": "equal-total", "files": []})
        self.assertEqual(ctx.exception.code, 400)
        for path in ("/source.csv", "/report.csv", "/benchmark-source.csv"):
            with self.assertRaises(HTTPError) as ctx:
                urlopen(self.base + path, timeout=5)
            self.assertEqual(ctx.exception.code, 404)

    def test_public_assets_are_served(self):
        for path, token in (("/", "Check before"), ("/replay.js", "/api/demo"), ("/replay.css", ".shop-list")):
            with urlopen(self.base + path, timeout=5) as result:
                self.assertIn(token, result.read().decode("utf-8"))

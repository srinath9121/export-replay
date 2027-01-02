"""Check the hosted artifact and its isolated Content Security Policy."""
import base64
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent

class WorkbenchHostingTests(unittest.TestCase):
    def test_hosted_artifact_matches_local_and_hashes(self):
        local = (ROOT / "experimental/workbench/index.html").read_bytes()
        hosted = (ROOT / "vercel-demo/public/workbench-preview.html").read_bytes()
        self.assertEqual(local, hosted)
        config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
        base, preview, *sample_downloads = config["headers"]
        self.assertEqual({entry["source"] for entry in sample_downloads},
                         {"/samples/ca-pilot-original.csv", "/samples/ca-pilot-report.csv"})
        for entry in sample_downloads:
            name = entry["source"].split("/")[-1]
            self.assertEqual(entry["headers"], [{"key": "Content-Disposition", "value": f'attachment; filename="{name}"'}])
        self.assertEqual(base["source"], r"/((?!workbench-preview\.html$).*)")
        self.assertEqual(preview["source"], "/workbench-preview.html")
        headers = {x["key"]: x["value"] for x in preview["headers"]}
        csp = headers["Content-Security-Policy"]
        baseline = {x["key"]: x["value"] for x in base["headers"]}["Content-Security-Policy"]
        self.assertIn("script-src 'self'; style-src 'self'; connect-src 'self'", baseline)
        self.assertNotIn("wasm-unsafe-eval", baseline)
        for directive in ("default-src 'none'", "connect-src 'none'", "worker-src blob:",
                          "img-src data:", "font-src 'none'", "base-uri 'none'",
                          "form-action 'none'", "frame-ancestors 'none'"):
            self.assertIn(directive, csp)
        self.assertNotIn("'unsafe-inline'", csp)
        self.assertNotIn("'unsafe-eval'", csp)
        self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        meta = re.search(rb'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', local).group(1).decode()
        self.assertEqual(meta.rstrip(';'), csp.removesuffix("; frame-ancestors 'none'"))
        self.assertIn("noindex", headers["X-Robots-Tag"])
        for value in re.findall(rb"<script[^>]*>(.*?)</script>|<style>(.*?)</style>", hosted, re.S):
            digest = base64.b64encode(hashlib.sha256(value[0] or value[1]).digest()).decode()
            self.assertIn("'sha256-" + digest + "'", csp)


    def test_navigation_header_visible_and_selected_page_exposed(self):
        css = (ROOT / "experimental/workbench/src/workbench.css").read_text(encoding="utf-8")
        body = (ROOT / "experimental/workbench/src/ui-body.html").read_text(encoding="utf-8")
        ui = (ROOT / "experimental/workbench/src/ui.js").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.mast\{[^}]*position:sticky;[^}]*top:0")
        self.assertIn('aria-current="page" data-page="home"', body)
        self.assertIn("aria-current", ui)
        self.assertIn("event.preventDefault()", ui)

"""Regression checks using synthetic CSVs only."""
import csv
import io
import json
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen

from export_replay_app import (AMOUNT_CHANGED, MAX_COMPARE_FILE, MAX_COMPARE_ROWS, App, PAGE,
                               compare_files, order_id, run_replay_case)


def compare(source, report, amounts=False):
    return compare_files({
        "compare_amounts": amounts,
        "source": {"name": "source.csv", "column": "order_id", "text": source},
        "report": {"name": "report.csv", "column": "order_id", "text": report},
    })


class ExportReplayTests(unittest.TestCase):
    def test_compare_page_uses_the_real_capacity(self):
        self.assertIn(f'data-max-file="{MAX_COMPARE_FILE}"', PAGE)
        self.assertIn(f'{MAX_COMPARE_ROWS:,} rows or', PAGE)
        self.assertIn('id="compare-options"', PAGE)
        self.assertIn('id="quick-sample"', PAGE)

    def test_exact_compare_row_limit(self):
        source = "order_id\n" + "".join(f"{i}\n" for i in range(MAX_COMPARE_ROWS))
        self.assertEqual(compare(source, source)["source_rows"], MAX_COMPARE_ROWS)
        with self.assertRaisesRegex(ValueError, "50,000"):
            compare(source + "extra\n", source)

    def test_built_in_replays_match_expected(self):
        for name in ("sample", "equal-counts", "benchmark"):
            with self.subTest(name=name):
                self.assertTrue(run_replay_case(name)["replay"]["matches_expected"])

    def test_equal_row_counts_hide_a_missing_and_repeated_order(self):
        result = run_replay_case("equal-counts")
        self.assertEqual((result["source_rows"], result["report_rows"]), (4, 4))
        missing, repeated = result["findings"]
        self.assertEqual((missing["kind"], missing["id"]), ("Missing", "4103"))
        self.assertEqual(missing["evidence"][1]["rows"], [])
        self.assertEqual((repeated["kind"], repeated["id"]), ("Duplicate", "4102"))
        self.assertEqual([
            [row["start"] for row in file["rows"]]
            for file in repeated["evidence"]
        ], [[3], [3, 4]])

    def test_large_replay_reports_distinct_id_findings(self):
        result = run_replay_case("benchmark")
        self.assertEqual((result["source_rows"], result["report_rows"]), (10_000, 10_000))
        self.assertEqual((result["missing"], result["extra"], result["duplicates"]), (12, 5, 7))
        self.assertEqual(result["finding_count"], 24)
        self.assertEqual(result["replay"]["source_name"], "benchmark-source.csv")
        finding = next(item for item in result["findings"] if item["id"] == "ORD-00341")
        self.assertEqual(finding["lines"], [342, 343])
        self.assertTrue(all(row["text"].startswith("ORD-00341,")
                            for row in finding["evidence"][1]["rows"]))

    def test_quoted_multiline_row_keeps_original_line_range(self):
        result = compare('order_id,note\r\n\r\n001,"one\r\ntwo"\r\n',
                         'order_id,note\r\n1,other\r\n')
        missing, extra = result["findings"]
        self.assertEqual((missing["id"], extra["id"]), ("001", "1"))
        self.assertEqual(missing["evidence"][0]["rows"], [{
            "start": 3, "end": 4, "text": '001,"one\r\ntwo"', "truncated": False,
        }])

    def test_findings_download_contains_references_not_raw_rows(self):
        result = compare("order_id,note\n001,private note\n", "order_id,note\n")
        downloaded = list(csv.DictReader(io.StringIO(result["findings_csv"])))
        self.assertEqual(downloaded, [{
            "finding_type": "Missing",
            "order_id": "001",
            "file_role": "Source",
            "file_name": "source.csv",
            "csv_line_numbers": "2",
        }])
        self.assertNotIn("private note", result["findings_csv"])

    def test_clean_and_invalid_inputs_are_distinct(self):
        clean = compare("order_id\n001\n", "order_id\n001\n")
        self.assertEqual(clean["finding_count"], 0)
        with self.assertRaisesRegex(ValueError, "expected one column named 'order_id'"):
            compare("order_id\n001\n", "different_column\n001\n")


class AmountCheckTests(unittest.TestCase):
    header = "order_id,order_date,order_total_inr\n"

    def check(self, source, report):
        return compare(self.header + source, self.header + report, amounts=True)

    def test_benchmark_finds_exactly_the_six_expected_changes(self):
        result = run_replay_case("benchmark-amounts")
        self.assertTrue(result["replay"]["matches_expected"])
        self.assertEqual(result["amount_check"], {
            "compared": 9981, "changed": 6, "uncheckable": 0, "skipped_repeated": 7,
        })
        actual = [item for item in result["findings"] if item["kind"] == "Amount changed"]
        self.assertEqual({item["id"] for item in actual}, {order_id(n) for n in AMOUNT_CHANGED})
        self.assertTrue(all(item["detail"].endswith("(+₹25.00)") for item in actual))
        self.assertEqual(result["finding_count"], 30)

    def test_exact_paise_and_two_original_refs(self):
        result = self.check("001,2026-12-08,7\n002,2026-12-08,0.10\n",
                            "002,2026-12-08,0.09\n001,2026-12-08,7.0\n")
        item, = result["findings"]
        self.assertEqual((item["id"], item["lines"]), ("002", [3, 2]))
        self.assertEqual(item["detail"], "Source ₹0.10 → Report ₹0.09 (−₹0.01)")
        rows = list(csv.DictReader(io.StringIO(result["findings_csv"])))
        self.assertEqual([(r["file_role"], r["csv_line_numbers"]) for r in rows],
                         [("Source", "3"), ("Report", "2")])
        self.assertNotIn("0.09", result["findings_csv"])

    def test_blank_and_invalid_amounts_are_not_guessed(self):
        result = self.check(
            "01,2026-12-08,0\n02,2026-12-08,5\n03,2026-12-08,7\n04,2026-12-08,8\n",
            "01,2026-12-08,\n02,2026-12-08,5.001\n03,2026-12-08,1e1\n04,2026-12-08,-8\n")
        self.assertEqual(result["amount_check"]["uncheckable"], 4)
        self.assertEqual(result["amount_check"]["changed"], 0)
        self.assertEqual({item["kind"] for item in result["findings"]}, {"Amount not checked"})
        self.assertIn("blank", result["findings"][0]["detail"])

    def test_date_mismatches_and_repeated_ids_are_not_compared(self):
        result = self.check(
            "01,2026-12-08,100\n02,2026-12-08,50\n03,2026-02-30,45\n",
            "01,2026-12-09,200\n02,2026-12-08,51\n02,2026-12-08,52\n03,2026-02-30,85\n")
        self.assertEqual(result["amount_check"], {
            "compared": 0, "changed": 0, "uncheckable": 2, "skipped_repeated": 1,
        })
        self.assertEqual([(f["kind"], f["id"]) for f in result["findings"]],
                         [("Duplicate", "02"), ("Amount not checked", "01"), ("Amount not checked", "03")])

    def test_amount_mode_is_opt_in_and_requires_normalized_columns(self):
        self.assertNotIn("amount_check", compare("order_id\n001\n", "order_id\n001\n"))
        with self.assertRaisesRegex(ValueError, "the amount check needs a separate 'order_date'"):
            compare("order_id\n001\n", "order_id\n001\n", amounts=True)

    def test_local_web_server_serves_the_replay_and_both_evidence_rows(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), App) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}/"
            try:
                with urlopen(url, timeout=5) as response:
                    html = response.read().decode()
                self.assertIn('data-replay="benchmark-amounts"', html)
                self.assertIn('id="compare-amounts"', html)
                request = Request(url + "compare", data=b'{"case":"benchmark-amounts"}',
                                  headers={"Content-Type": "application/json"})
                with urlopen(request, timeout=5) as response:
                    result = json.load(response)
                self.assertEqual(result["amount_check"]["changed"], 6)
                item = next(f for f in result["findings"] if f["id"] == "ORD-00511")
                self.assertTrue(all(file["rows"] for file in item["evidence"]))
            finally:
                server.shutdown()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()

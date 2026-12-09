"""Regression checks using synthetic CSVs only."""
import csv
import io
import unittest

from export_replay_app import compare_files, run_replay_case


def compare(source, report):
    return compare_files({
        "source": {"name": "source.csv", "column": "order_id", "text": source},
        "report": {"name": "report.csv", "column": "order_id", "text": report},
    })


class ExportReplayTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()

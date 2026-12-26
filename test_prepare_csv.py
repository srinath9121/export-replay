"""Regression tests for the local CSV mapping step, using fictional inputs only."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from prepare_csv import compare_prepared, prepare


class PrepareCSVTests(unittest.TestCase):
    def test_explicit_column_mapping_preserves_leading_zeroes(self):
        source = prepare("Invoice,Value\n001,4\n1,4\n", "source.csv", "Invoice")
        report = prepare("ID\n1\n001\n", "report.csv", "ID")
        self.assertEqual(source["preview"]["changed_ids"], 0)
        self.assertEqual(set(source["records"]), {"001", "1"})
        self.assertEqual(compare_prepared(source, report)["finding_count"], 0)

    def test_safe_opt_in_mapping_and_original_evidence(self):
        source = prepare('Invoice,day,gross,note\r\n\r\n INV-0045 ,2026-12-08,10.00,"a\r\nb"\r\n',
                         "source.csv", "Invoice", "day", "gross", trim=True, prefix="INV-")
        report = prepare("Order,Date,Total\n0045,2026-12-08,9.99\n",
                         "report.csv", "Order", "Date", "Total")
        self.assertEqual(source["preview"]["changed_ids"], 1)
        self.assertEqual(source["preview"]["changes"],
                         [{"original_id": " INV-0045 ", "mapped_id": "0045", "start": 3, "end": 4}])
        result = compare_prepared(source, report, amounts=True)
        item, = result["findings"]
        self.assertEqual((item["id"], item["kind"]), ("0045", "Amount changed"))
        self.assertEqual(result["amount_check"]["changed"], 1)
        self.assertEqual(item["evidence"][0]["rows"],
                         [{"original_id": " INV-0045 ", "start": 3, "end": 4}])
        self.assertEqual(item["evidence"][1]["rows"],
                         [{"original_id": "0045", "start": 2, "end": 2}])
        self.assertNotIn("findings_csv", result)

    def test_collision_is_never_a_clean_match(self):
        source = prepare("Invoice\nABC\n" + "ABC\n" * 12 + "abc\n",
                         "source.csv", "Invoice", uppercase=True)
        report = prepare("Invoice\nABC\n", "report.csv", "Invoice")
        self.assertEqual(source["preview"]["collision_count"], 1)
        examples = source["preview"]["collisions"][0]["examples"]
        self.assertEqual({item["original_id"] for item in examples}, {"ABC", "abc"})
        with self.assertRaisesRegex(ValueError, "collisions"):
            compare_prepared(source, report)

    def test_duplicate_identical_ids_remain_duplicate(self):
        source = prepare("Invoice\nABC\nABC\n", "source.csv", "Invoice")
        report = prepare("Invoice\nABC\n", "report.csv", "Invoice")
        self.assertEqual(source["preview"]["collision_count"], 0)
        self.assertEqual(compare_prepared(source, report)["duplicates"], 1)

    def test_prefix_is_explicit_and_must_be_present(self):
        with self.assertRaisesRegex(ValueError, "lacks the agreed prefix"):
            prepare("ID\nORD-001\n001\n", "file.csv", "ID", prefix="ORD-")
        with self.assertRaisesRegex(ValueError, "blank or invalid ID"):
            prepare("ID\nORD-\n", "file.csv", "ID", prefix="ORD-")

    def test_missing_duplicate_and_reused_headers_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            prepare("ID,ID\na,b\n", "file.csv", "ID")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            prepare("ID\na\n", "file.csv", "Order")
        with self.assertRaisesRegex(ValueError, "different"):
            prepare("ID,Day\na,b\n", "file.csv", "ID", "Day", "ID")
        with self.assertRaisesRegex(ValueError, "together"):
            prepare("ID,Day\na,b\n", "file.csv", "ID", "Day")

    def test_blank_amount_is_not_zero(self):
        source = prepare("ID,Date,Total\n1,2026-12-08,\n", "source.csv", "ID", "Date", "Total")
        report = prepare("ID,Date,Total\n1,2026-12-08,0\n", "report.csv", "ID", "Date", "Total")
        result = compare_prepared(source, report, amounts=True)
        self.assertEqual(result["amount_check"]["uncheckable"], 1)
        self.assertEqual(result["findings"][0]["kind"], "Amount not checked")

    def test_invalid_csv_and_malformed_row_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "inconsistent column count"):
            prepare("ID,Amount\na\n", "file.csv", "ID")
        with self.assertRaisesRegex(ValueError, "invalid CSV"):
            prepare('ID\n"unfinished\n', "file.csv", "ID")

    def test_cli_preview_compare_and_blocked_status(self):
        script = Path(__file__).with_name("prepare_csv.py")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.csv"
            report = Path(folder) / "report.csv"
            source.write_text("Invoice\nINV-001\n", encoding="utf-8")
            report.write_text("Order\n001\n", encoding="utf-8")
            args = [sys.executable, "-B", str(script), str(source), str(report),
                    "--source-id", "Invoice", "--report-id", "Order",
                    "--source-prefix", "INV-"]
            preview = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertIsNone(json.loads(preview.stdout)["comparison"])
            compared = subprocess.run(args + ["--compare"], capture_output=True, text=True)
            self.assertEqual(compared.returncode, 0, compared.stderr)
            self.assertEqual(json.loads(compared.stdout)["comparison"]["finding_count"], 0)
            source.write_text("Invoice\nABC\nabc\n", encoding="utf-8")
            blocked = subprocess.run(args[:-2] + ["--uppercase-ids", "--compare"],
                                     capture_output=True, text=True)
            self.assertEqual(blocked.returncode, 2, blocked.stderr)
            self.assertIsNone(json.loads(blocked.stdout)["comparison"])

    def test_scoped_ids_distinguish_branches_and_report_amounts(self):
        source = prepare("Shop,Invoice,Date,Total\nA,0045,2026-12-08,100\nB,0045,2026-12-08,200\n",
                         "source.csv", "Invoice", "Date", "Total", scope_column="Shop")
        report = prepare("Branch,Order,Day,Amount\nB,0045,2026-12-08,199\nA,0045,2026-12-08,100\n",
                         "report.csv", "Order", "Day", "Amount", scope_column="Branch")
        result = compare_prepared(source, report, amounts=True)
        self.assertEqual(result["duplicates"], 0)
        self.assertEqual(result["amount_check"]["compared"], 2)
        item, = result["findings"]
        self.assertEqual((item["scope_id"], item["id"], item["kind"]),
                         ("B", "0045", "Amount changed"))
        self.assertEqual(item["evidence"][0]["rows"][0]["start"], 3)
        self.assertEqual(item["evidence"][1]["rows"][0]["scope_id"], "B")

    def test_duplicate_within_same_scope_and_missing_in_another(self):
        source = prepare("Shop,ID\nA,045\nB,045\n", "source.csv", "ID", scope_column="Shop")
        report = prepare("Shop,ID\nA,045\nA,045\n", "report.csv", "ID", scope_column="Shop")
        result = compare_prepared(source, report)
        self.assertEqual({(item["kind"], item["scope_id"], item["id"])
                          for item in result["findings"]},
                         {("Missing", "B", "045"), ("Duplicate", "A", "045")})

    def test_scopes_and_ids_are_exact_and_separator_safe(self):
        text = 'Shop,ID\n001,01\n1,01\nA|B,C\nA,B|C\n"A,B","C,D"\n'
        source = prepare(text, "source.csv", "ID", scope_column="Shop")
        report = prepare(text, "report.csv", "ID", scope_column="Shop")
        self.assertEqual(len(source["records"]), 5)
        self.assertEqual(compare_prepared(source, report)["finding_count"], 0)

    def test_normalization_collisions_are_scoped(self):
        different = prepare("Shop,ID\nA,abc\nB,ABC\n", "file.csv", "ID",
                            uppercase=True, scope_column="Shop")
        self.assertEqual(different["preview"]["collision_count"], 0)
        same = prepare("Shop,ID\nA,abc\nA,ABC\n", "file.csv", "ID",
                       uppercase=True, scope_column="Shop")
        collision, = same["preview"]["collisions"]
        self.assertEqual((collision["scope_id"], collision["mapped_id"]), ("A", "ABC"))

    def test_invalid_scope_or_mixed_key_modes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "blank or invalid scope"):
            prepare("Shop,ID\n,001\n", "file.csv", "ID", scope_column="Shop")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            prepare("ID\n001\n", "file.csv", "ID", scope_column="Shop")
        with self.assertRaisesRegex(ValueError, "different"):
            prepare("ID\n001\n", "file.csv", "ID", scope_column="ID")
        with self.assertRaisesRegex(ValueError, "composite ID exceeds"):
            prepare("Shop,ID\n" + "S" * 250 + ",123456789\n", "file.csv", "ID",
                    scope_column="Shop")
        source = prepare("Shop,ID\nA,001\n", "source.csv", "ID", scope_column="Shop")
        report = prepare("ID\n001\n", "report.csv", "ID")
        with self.assertRaisesRegex(ValueError, "both files"):
            compare_prepared(source, report)

    def test_cli_scope_requires_both_and_compares_exact_pairs(self):
        script = Path(__file__).with_name("prepare_csv.py")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.csv"
            report = Path(folder) / "report.csv"
            source.write_text("Shop,Invoice\nA,001\nB,001\n", encoding="utf-8")
            report.write_text("Branch,Order\nB,001\nA,001\n", encoding="utf-8")
            args = [sys.executable, "-B", str(script), str(source), str(report),
                    "--source-id", "Invoice", "--report-id", "Order",
                    "--source-scope", "Shop"]
            invalid = subprocess.run(args + ["--compare"], capture_output=True, text=True)
            self.assertEqual(invalid.returncode, 2)
            result = subprocess.run(args + ["--report-scope", "Branch", "--compare"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["comparison"]["finding_count"], 0)

    def test_cli_preserves_source_files_and_findings_exit_code(self):
        script = Path(__file__).with_name("prepare_csv.py")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.csv"
            report = Path(folder) / "report.csv"
            source.write_bytes(b"ID\r\n001\r\n")
            report.write_bytes(b"ID\r\n1\r\n")
            before = (source.read_bytes(), report.read_bytes())
            result = subprocess.run([sys.executable, "-B", str(script), str(source), str(report),
                                     "--source-id", "ID", "--report-id", "ID", "--compare"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads(result.stdout)["comparison"]["finding_count"], 2)
            self.assertEqual((source.read_bytes(), report.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()

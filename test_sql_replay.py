"""Verify the sample query and the gate's exit codes."""
from pathlib import Path
import subprocess
import sys
import unittest

from check_sql_replay import SOURCE, run


class SQLReplayTests(unittest.TestCase):
    def command(self, mode):
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("check_sql_replay.py")), mode],
            capture_output=True, text=True, timeout=15,
        )

    def test_broken_join_fails_even_when_count_and_total_match(self):
        command = self.command("broken")
        self.assertEqual(command.returncode, 1, command.stderr)
        self.assertIn("Baseline: 3 rows | INR 1,550", command.stdout)
        self.assertIn("Candidate: 3 rows | INR 1,550", command.stdout)
        self.assertIn("Missing: payment 103", command.stdout)
        self.assertIn("Duplicate: payment 102", command.stdout)

    def test_fixed_join_passes(self):
        command = self.command("fixed")
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertIn("PASS:", command.stdout)
        self.assertEqual(run("fixed")[0], list(SOURCE))

    def test_reordering_alone_passes(self):
        command = self.command("reordered")
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertIn("PASS:", command.stdout)
        self.assertEqual(run("reordered")[0], list(reversed(SOURCE)))

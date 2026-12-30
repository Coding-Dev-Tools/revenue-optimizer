"""Regression tests for documented console commands against fresh synthetic data."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ConsoleReportingTest(unittest.TestCase):
    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return result.stdout

    def test_scan_matches_export(self):
        output = self.run_cli("scan", "--top", "2")
        self.assertIn("not realized revenue", output)
        self.assertEqual(sum(line.startswith(("1. [", "2. [")) for line in output.splitlines()), 2)
        with tempfile.TemporaryDirectory() as temp:
            self.run_cli("report", "--format", "all", "--output", temp, "--top", "2")
            report = json.loads((Path(temp) / "optimization_report.json").read_text())
            for row in report["opportunities"][:2]:
                self.assertIn(row["title"], output)
                self.assertIn(f'${row["revenue_gain_monthly"]:,.2f}', output)
            self.assertTrue((Path(temp) / "optimization_report.csv").is_file())

    def test_plan_prints_weeks_and_tasks(self):
        output = self.run_cli("plan")
        self.assertIn("not realized revenue", output)
        for week in range(1, 5):
            self.assertIn(f"Week {week}:", output)
        self.assertIn("    - ", output)

    def test_simulate_prints_selected_count_and_six_months(self):
        output = self.run_cli("simulate", "--top", "2")
        self.assertIn("not realized revenue", output)
        self.assertIn("Opportunities modeled: 2", output)
        for month in range(1, 7):
            self.assertIn(f"Month {month}:", output)

    def test_empty_input_is_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            output = self.run_cli("scan", "--data-dir", temp)
        self.assertIn("No opportunities found", output)


if __name__ == "__main__":
    unittest.main()

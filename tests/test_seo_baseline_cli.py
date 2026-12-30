import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIELDS = "date,keyword,position,impressions,clicks,ctr,search_volume,cpc".split(",")


@pytest.mark.parametrize("rows, expected", [
    ([("2026-12-01", "alpha", 10, 100, 10, .1, 1000, 2),
      ("2026-12-02", "alpha", 10, 100, 10, .1, 1000, 2)], 30.0),
    ([("2026-12-01", "alpha", 10, 100, 10, .1, 1000, 2),
      ("2026-12-02", "alpha", 10, 100, 20, .2, 1000, 4)], 75.0),
    ([("2026-12-02", "alpha", 10, 100, 20, .2, 1000, 4),
      ("2026-12-01", "alpha", 10, 100, 10, .1, 1000, 2)], 75.0),
    ([("2026-12-01", "alpha", 10, 100, 10, .1, 1000, 2),
      ("2026-12-01", "beta", 10, 100, 5, .05, 1000, 4),
      ("2026-12-02", "alpha", 10, 100, 10, .1, 1000, 2)], 45.0),
    ([], 0.0),
])
def test_seo_period_baseline_cli(tmp_path, rows, expected):
    data = tmp_path / "data"
    data.mkdir()
    with (data / "seo_performance.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    output = tmp_path / "out"
    report = subprocess.run([sys.executable, "-B", str(ROOT / "main.py"),
        "report", "--format", "all", "--data-dir", str(data), "--output", str(output)],
        text=True, capture_output=True, check=True)
    summary = json.loads((output / "optimization_report.json").read_text())["summary"]
    assert summary["channels"]["seo"]["avg_daily_revenue"] == expected / 30
    assert f"Modeled monthly baseline: ${expected:,.2f}" in report.stdout
    assert (output / "optimization_report.csv").is_file()
    simulated = subprocess.run([sys.executable, "-B", str(ROOT / "main.py"),
        "simulate", "--data-dir", str(data)], text=True, capture_output=True, check=True)
    assert f"Modeled monthly baseline: ${expected:,.2f}" in simulated.stdout

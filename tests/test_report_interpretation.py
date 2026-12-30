"""Report interpretation and precision regression tests (synthetic data only)."""
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = "date,keyword,position,impressions,clicks,ctr,search_volume,cpc".split(",")
JSON_FIELDS = {"generated", "summary", "opportunities", "monthly_plan"}
CSV_FIELDS = [
    "id", "channel", "title", "description", "current_value", "projected_value",
    "revenue_gain_monthly", "revenue_gain_annual", "effort", "impact", "roi_score",
    "priority",
]
LABEL = "Modeled estimate, not realized revenue."


def run_report(tmp_path, rows):
    data = tmp_path / "data"
    data.mkdir()
    with (data / "seo_performance.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    out = tmp_path / "out"
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "main.py"), "report",
         "--format", "all", "--data-dir", str(data), "--output", str(out)],
        capture_output=True, text=True, check=True,
    )
    report = json.loads((out / "optimization_report.json").read_text())
    with (out / "optimization_report.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == CSV_FIELDS
        records = list(reader)
    assert set(report) == JSON_FIELDS
    return result, report, records, out


def test_detached_report_clarity_preserves_fields(tmp_path):
    _, report, csv_records, out = run_report(tmp_path, [
        ("2026-12-01", "alpha", 15, 100, 10, .1, 1000, 2),
    ])
    assert report["opportunities"] and csv_records
    expected = {"id", "channel", "title", "description", "current_value", "projected_value",
                "revenue_gain_monthly", "revenue_gain_annual", "effort", "impact", "roi_score",
                "priority", "action_steps", "metrics"}
    assert all(set(row) == expected for row in report["opportunities"])
    assert set(report["summary"]) == {
        "total_opportunities", "total_monthly_gain", "total_annual_gain", "channels",
    }
    assert set(report["summary"]["channels"]["seo"]) == {
        "avg_daily_revenue", "opportunity_count", "total_potential_gain",
    }
    assert all(set(row) == {"week", "task_count", "estimated_hours", "projected_revenue_gain",
                            "opportunities", "tasks"} for row in report["monthly_plan"])
    assert all(row["description"].startswith(LABEL + " ") for row in report["opportunities"])
    assert all(row["description"].startswith(LABEL + " ") for row in csv_records)
    assert {row["id"] for row in report["opportunities"]} == {row["id"] for row in csv_records}
    for ext in ("json", "csv"):
        text = (out / f"optimization_report.{ext}.notes.txt").read_text()
        assert "not realized revenue" in text
        assert "SEO" in text and "proxy" in text
        assert "observed days" in text


def test_empty_exports_have_interpretation_notes(tmp_path):
    _, report, records, out = run_report(tmp_path, [])
    assert report["opportunities"] == records == []
    for ext in ("json", "csv"):
        assert "not realized revenue" in (out / f"optimization_report.{ext}.notes.txt").read_text()


def test_precise_daily_baseline_rounds_only_after_scaling(tmp_path):
    result, report, _, _ = run_report(tmp_path, [
        ("2026-12-01", "alpha", 10, 100, 10, .1, 1000, 2),
        ("2026-12-02", "alpha", 10, 100, 0, 0, 1000, 2),
        ("2026-12-03", "alpha", 10, 100, 0, 0, 1000, 2),
    ])
    # Keep legacy daily export precision; use exact daily average for the 30-day model.
    assert report["summary"]["channels"]["seo"]["avg_daily_revenue"] == .33
    assert "Modeled monthly baseline: $10.00" in result.stdout

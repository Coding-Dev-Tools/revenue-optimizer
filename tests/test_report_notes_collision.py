"""Export note collision safety regressions using disposable synthetic files."""
import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIELDS = "date,keyword,position,impressions,clicks,ctr,search_volume,cpc".split(",")
SENTINEL = b"unrelated existing user notes\n"
MAIN_JSON = b"existing JSON report sentinel\n"
MAIN_CSV = b"existing CSV report sentinel\n"


def paths(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    with (data / "seo_performance.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerow(("2026-12-01", "alpha", 15, 100, 10, .1, 1000, 2))
    out = tmp_path / "out"
    out.mkdir()
    json_path = out / "optimization_report.json"
    csv_path = out / "optimization_report.csv"
    return data, out, json_path, csv_path


def notes(path):
    return Path(f"{path}.notes.txt")


def run_report(data, out, fmt):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "main.py"), "report", "--format",
         fmt, "--data-dir", str(data), "--output", str(out)],
        capture_output=True, text=True,
    )


@pytest.mark.parametrize("fmt, kind", [("json", "file"), ("csv", "directory")])
def test_single_format_collision_preserves_main_and_notes(tmp_path, fmt, kind):
    data, out, json_path, csv_path = paths(tmp_path)
    main = json_path if fmt == "json" else csv_path
    main.write_bytes(MAIN_JSON)
    companion = notes(main)
    if kind == "file":
        companion.write_bytes(SENTINEL)
    else:
        companion.mkdir()
    result = run_report(data, out, fmt)
    assert result.returncode != 0
    assert main.read_bytes() == MAIN_JSON
    if kind == "file":
        assert companion.read_bytes() == SENTINEL
    else:
        assert companion.is_dir()


@pytest.mark.parametrize("kind", ["file", "directory"])
def test_all_formats_preflight_before_first_report_write(tmp_path, kind):
    data, out, json_path, csv_path = paths(tmp_path)
    json_path.write_bytes(MAIN_JSON)
    csv_path.write_bytes(MAIN_CSV)
    companion = notes(csv_path)
    if kind == "file":
        companion.write_bytes(SENTINEL)
    else:
        companion.mkdir()
    result = run_report(data, out, "all")
    assert result.returncode != 0
    assert json_path.read_bytes() == MAIN_JSON
    assert csv_path.read_bytes() == MAIN_CSV
    assert not notes(json_path).exists()
    if kind == "file":
        assert companion.read_bytes() == SENTINEL
    else:
        assert companion.is_dir()


def test_repeated_export_retains_identical_notes_without_rewrite(tmp_path):
    data, out, json_path, csv_path = paths(tmp_path)
    assert run_report(data, out, "all").returncode == 0
    companions = [notes(json_path), notes(csv_path)]
    initial = [path.read_bytes() for path in companions]
    for path in companions:
        os.utime(path, (1000000000, 1000000000))
    before = [path.stat().st_mtime_ns for path in companions]
    assert run_report(data, out, "all").returncode == 0
    assert [path.read_bytes() for path in companions] == initial
    assert [path.stat().st_mtime_ns for path in companions] == before
    assert all(b"not realized revenue" in body for body in initial)


def test_direct_reporter_export_rejects_collision_before_main(tmp_path):
    from optimizer import RevenueOptimizer
    from reporter import Reporter

    data, _, json_path, _ = paths(tmp_path)
    optimizer = RevenueOptimizer(str(data))
    optimizer.scan()
    json_path.write_bytes(MAIN_JSON)
    notes(json_path).write_bytes(SENTINEL)
    with pytest.raises(FileExistsError):
        Reporter(optimizer).export_json(json_path)
    assert json_path.read_bytes() == MAIN_JSON
    assert notes(json_path).read_bytes() == SENTINEL


def test_primary_overlapping_another_report_note_preserves_files(tmp_path):
    from optimizer import RevenueOptimizer
    from reporter import REPORT_NOTES, Reporter

    data, _, _, csv_path = paths(tmp_path)
    optimizer = RevenueOptimizer(str(data))
    optimizer.scan()
    primary_alias = notes(csv_path)
    primary_alias.write_bytes(REPORT_NOTES.encode("utf-8"))
    csv_path.write_bytes(MAIN_CSV)
    with pytest.raises(FileExistsError, match="distinct"):
        Reporter(optimizer).export_reports(json_path=primary_alias, csv_path=csv_path)
    assert csv_path.read_bytes() == MAIN_CSV
    assert primary_alias.read_bytes() == REPORT_NOTES.encode("utf-8")
    assert not notes(primary_alias).exists()


@pytest.mark.parametrize("relative_alias", [False, True])
def test_same_primary_normalized_paths_preserve_sentinel(tmp_path, relative_alias):
    from optimizer import RevenueOptimizer
    from reporter import Reporter

    data, out, _, csv_path = paths(tmp_path)
    optimizer = RevenueOptimizer(str(data))
    optimizer.scan()
    csv_path.write_bytes(MAIN_CSV)
    if relative_alias:
        sub = out / "alias"
        sub.mkdir()
        json_path = sub / ".." / csv_path.name
    else:
        json_path = csv_path
    with pytest.raises(FileExistsError, match="distinct"):
        Reporter(optimizer).export_reports(json_path=json_path, csv_path=csv_path)
    assert csv_path.read_bytes() == MAIN_CSV
    assert not notes(csv_path).exists()

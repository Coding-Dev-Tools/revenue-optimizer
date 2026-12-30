"""
Output generation for Revenue Optimization Engine.
Console reports, JSON export, CSV export, executive summary, monthly action plan.
"""

import csv
import json
import os
import sys
from datetime import datetime


def _write_line(text):
    """Write one user-facing console line without suppressing lint."""
    sys.stdout.write(text + "\n")


MODEL_LABEL = "Modeled estimate, not realized revenue."
REPORT_NOTES = (
    "Revenue Optimizer report interpretation\n"
    "Projected gains, opportunity scores and action-plan totals are model estimates, "
    "not realized revenue, cash receipts or guarantees.\n"
    "Annual gain is the monthly modeled gain multiplied by 12. "
    "Opportunity gains may overlap or rely on assumptions.\n"
    "Estimated baseline uses averages across the distinct observed days for each "
    "channel, extrapolated to 30 days; gaps are not filled. "
    "SEO baseline uses a clicks-times-CPC-times-0.05 proxy, not observed revenue. "
    "Other channel baselines rely on supplied inputs, not verified cash receipts.\n"
    "Daily revenue values in the JSON export are rounded to cents for display. "
    "The monthly baseline is calculated before daily rounding.\n"
)


def _existing_report_notes_match(path, content):
    """Reuse an existing regular file only when its bytes already match."""
    if not os.path.lexists(path):
        return False
    if os.path.islink(path) or not os.path.isfile(path):
        raise FileExistsError(f"Report notes destination is not a regular file: {path}")
    with open(path, "rb") as f:
        if f.read(len(content) + 1) != content:
            raise FileExistsError(f"Report notes destination has different content: {path}")
    return True


def _prepare_report_notes(output_paths):
    """Check all note destinations before creating any or replacing reports."""
    content = REPORT_NOTES.encode("utf-8")
    output_paths = list(output_paths)
    paths = [f"{path}.notes.txt" for path in output_paths]
    destinations = [*output_paths, *paths]
    normalized = [os.path.normcase(os.path.realpath(path)) for path in destinations]
    if len(set(normalized)) != len(normalized):
        raise FileExistsError("Report and notes destinations must be distinct")
    for path in paths:
        _existing_report_notes_match(path, content)
    for path in paths:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if _existing_report_notes_match(path, content):
            continue
        try:
            with open(path, "xb") as f:
                f.write(content)
        except FileExistsError:
            # A concurrent creator may have won. Never replace its bytes.
            if not _existing_report_notes_match(path, content):
                raise


class Reporter:
    """Generate reports from optimization results."""

    def __init__(self, optimizer):
        self.opt = optimizer

    def console_report(self, top_n=15):
        """Print prioritized opportunity table with ASCII charts."""
        opps = self.opt.get_top(top_n)
        _write_line("Opportunity estimates (not realized revenue)")
        if not opps:
            _write_line("No opportunities found in the supplied data.")
            return
        max_roi = max(o.roi_score for o in opps)
        for ch, summary in sorted(self.opt.summaries.items(), key=lambda x: -x[1].total_potential_gain):
            _write_line(f"{ch.value}: {summary.opportunity_count} opportunities; "
                  f"estimated monthly potential ${summary.total_potential_gain:,.2f}")
        for i, opp in enumerate(opps, 1):
            filled = int(max(0, opp.roi_score) / max(max_roi, 0.01) * 15)
            chart = "#" * filled + "." * (15 - filled)
            _write_line(f"{i}. [{opp.channel.value}] {opp.title} | "
                  f"priority {opp.priority.value} | ROI {opp.roi_score:.2f} [{chart}] | "
                  f"estimated monthly gain ${opp.revenue_gain_monthly:,.2f}")
        _write_line(f"Estimated monthly gain for shown opportunities: ${sum(o.revenue_gain_monthly for o in opps):,.2f}")

    def executive_summary(self):
        """High-level revenue impact projection."""
        self.simulate_report()
        for i, opp in enumerate(self.opt.get_top(5), 1):
            _write_line(f"Next action {i}: {opp.title}")

    def export_reports(self, *, json_path=None, csv_path=None):
        """Preflight all requested note companions, then write the reports."""
        _prepare_report_notes(path for path in (json_path, csv_path) if path is not None)
        if json_path is not None:
            self._export_json(json_path)
        if csv_path is not None:
            self._export_csv(csv_path)

    def export_json(self, output_path):
        """Export full opportunity data with action plans."""
        self.export_reports(json_path=output_path)

    def _export_json(self, output_path):
        plans = self.opt.generate_monthly_plan()
        data = {
            "generated": datetime.now().isoformat(),
            "summary": {
                "total_opportunities": len(self.opt.opportunities),
                "total_monthly_gain": sum(o.revenue_gain_monthly for o in self.opt.opportunities),
                "total_annual_gain": sum(o.revenue_gain_annual for o in self.opt.opportunities),
                "channels": {}
            },
            "opportunities": [],
            "monthly_plan": []
        }

        for ch, s in self.opt.summaries.items():
            data["summary"]["channels"][ch.value] = {
                "avg_daily_revenue": round(s.avg_daily_revenue, 2),
                "opportunity_count": s.opportunity_count,
                "total_potential_gain": s.total_potential_gain
            }

        for opp in self.opt.opportunities:
            data["opportunities"].append({
                "id": opp.id,
                "channel": opp.channel.value,
                "title": opp.title,
                "description": f"{MODEL_LABEL} {opp.description}",
                "current_value": opp.current_value,
                "projected_value": opp.projected_value,
                "revenue_gain_monthly": opp.revenue_gain_monthly,
                "revenue_gain_annual": opp.revenue_gain_annual,
                "effort": opp.effort.name,
                "impact": opp.impact.name,
                "roi_score": opp.roi_score,
                "priority": opp.priority.value,
                "action_steps": opp.action_steps,
                "metrics": opp.metrics
            })

        for plan in plans:
            data["monthly_plan"].append({
                "week": plan.week,
                "task_count": len(plan.tasks),
                "estimated_hours": plan.estimated_hours,
                "projected_revenue_gain": plan.projected_revenue_gain,
                "opportunities": [o.title for o in plan.opportunities],
                "tasks": plan.tasks
            })

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(data, f, indent=2)

    def export_csv(self, output_path):
        """Export opportunities as CSV spreadsheet."""
        self.export_reports(csv_path=output_path)

    def _export_csv(self, output_path):
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        fields = [
            "id", "channel", "title", "description", "current_value",
            "projected_value", "revenue_gain_monthly", "revenue_gain_annual",
            "effort", "impact", "roi_score", "priority"
        ]
        with open(output_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for opp in self.opt.opportunities:
                writer.writerow({
                    "id": opp.id,
                    "channel": opp.channel.value,
                    "title": opp.title,
                    "description": f"{MODEL_LABEL} {opp.description}",
                    "current_value": opp.current_value,
                    "projected_value": opp.projected_value,
                    "revenue_gain_monthly": opp.revenue_gain_monthly,
                    "revenue_gain_annual": opp.revenue_gain_annual,
                    "effort": opp.effort.name,
                    "impact": opp.impact.name,
                    "roi_score": opp.roi_score,
                    "priority": opp.priority.value,
                })

    def monthly_action_plan(self):
        """Print week-by-week optimization tasks."""
        _write_line("Monthly action plan (estimates, not realized revenue)")
        plans = self.opt.generate_monthly_plan()
        for plan in plans:
            _write_line(f"Week {plan.week}: {plan.estimated_hours:g} estimated hours; "
                  f"estimated monthly gain ${plan.projected_revenue_gain:,.2f}")
            if not plan.opportunities:
                _write_line("  No opportunities scheduled.")
            for opp in plan.opportunities:
                _write_line(f"  {opp.title}")
                for step in opp.action_steps:
                    _write_line(f"    - {step}")

    def simulate_report(self, top_n=None):
        """Print simulation results."""
        sim = self.opt.simulate(top_n)
        _write_line("Revenue simulation (model estimates, not realized revenue)")
        _write_line(f"Opportunities modeled: {sim.opportunities_applied}")
        _write_line(f"Modeled monthly baseline: ${sim.baseline_monthly:,.2f}")
        _write_line(f"Modeled monthly gain at full adoption: ${sim.gain_monthly:,.2f}")
        _write_line(f"Modeled monthly revenue at full adoption: ${sim.optimized_monthly:,.2f}")
        for i, proj in enumerate(sim.monthly_projections, 1):
            _write_line(f"Month {i}: ${proj:,.2f} (modeled revenue)")
        _write_line(f"Modeled cumulative gain: ${sum(p - sim.baseline_monthly for p in sim.monthly_projections):,.2f}")

from __future__ import annotations

import json
from pathlib import Path

import openpyxl

from agriprice.config import EXPORTS_DIR, REPORTS_DIR, TABLEAU_DIR


def test_generated_outputs_exist_and_have_expected_structure() -> None:
    summary_path = REPORTS_DIR / "pipeline_summary.json"
    assert summary_path.exists(), "Run pipeline before running export integration test"

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["etl"]["clean_rows"] >= 50000
    assert summary["analytics"]["total_spikes_flagged"] > 0

    dashboard_path = REPORTS_DIR / "agriprice_dashboard.html"
    assert dashboard_path.exists()
    html_text = dashboard_path.read_text(encoding="utf-8")
    assert "AgriPrice" in html_text
    assert "Plotly.newPlot" in html_text

    xlsx_path = EXPORTS_DIR / "AgriPrice_Procurement_Workbook.xlsx"
    assert xlsx_path.exists()
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    assert set(wb.sheetnames) == {
        "Executive Summary",
        "Procurement Comparator",
        "Margin & Timing Planner",
        "Flagged State Spikes",
        "Quarterly Seasonality",
    }
    planner_ws = wb["Margin & Timing Planner"]
    assert str(planner_ws["H5"].value).startswith("=E5-D5")

    for fname in (
        "fact_state_daily_prices.csv",
        "fact_state_anomalies.csv",
        "mart_quarterly_seasonality.csv",
        "mart_procurement_comparator.csv",
        "fact_mandi_prices_clean.csv",
        "TABLEAU_GUIDE.md",
    ):
        assert Path(TABLEAU_DIR / fname).exists()

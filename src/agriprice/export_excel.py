from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

from .config import DB_PATH, EXPORTS_DIR, ensure_directories

HEADER_FILL = PatternFill(start_color="1B4332", end_color="1B4332", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="D8F3DC", end_color="D8F3DC", fill_type="solid")
ALT_ROW_FILL = PatternFill(start_color="F8FAF9", end_color="F8FAF9", fill_type="solid")
ALERT_FILL = PatternFill(start_color="FDE2E1", end_color="FDE2E1", fill_type="solid")
GOOD_FILL = PatternFill(start_color="E6F4EA", end_color="E6F4EA", fill_type="solid")

HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=15, bold=True, color="1B4332")
SECTION_FONT = Font(name="Calibri", size=12, bold=True, color="2D6A4F")
BODY_FONT = Font(name="Calibri", size=10, color="1F2933")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="1F2933")

THIN_BORDER = Border(
    left=Side(style="thin", color="D1D5DB"),
    right=Side(style="thin", color="D1D5DB"),
    top=Side(style="thin", color="D1D5DB"),
    bottom=Side(style="thin", color="D1D5DB"),
)


def _style_table(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    start_row: int,
    headers: list[str],
    rows: list[list],
    currency_cols: set[int] | None = None,
    pct_cols: set[int] | None = None,
) -> int:
    currency_cols = currency_cols or set()
    pct_cols = pct_cols or set()

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[start_row].height = 26

    for r_offset, row_vals in enumerate(rows, start=1):
        r_idx = start_row + r_offset
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r_idx, column=col_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if r_offset % 2 == 0:
                cell.fill = ALT_ROW_FILL
            if col_idx in currency_cols:
                cell.number_format = "₹#,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx in pct_cols:
                cell.number_format = "0.00\"%\""
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif isinstance(val, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    return start_row + len(rows)


def _auto_fit_columns(ws: openpyxl.worksheet.worksheet.Worksheet, min_w: int = 12, max_w: int = 34) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            val_str = str(cell.value or "")
            if val_str.startswith("="):
                val_str = "₹10,000.00"
            max_len = max(max_len, len(val_str))
        ws.column_dimensions[col_letter].width = max(min_w, min(max_w, max_len + 4))


def export_excel_workbook(
    etl_stats: Dict[str, int],
    analytics_stats: Dict[str, object],
    db_path: Path = DB_PATH,
    output_path: Path = EXPORTS_DIR / "AgriPrice_Procurement_Workbook.xlsx",
) -> Path:
    ensure_directories()
    conn = sqlite3.connect(db_path)
    try:
        comparator_df = pd.read_sql_query("SELECT * FROM mart_procurement_comparator", conn)
        anomalies_df = pd.read_sql_query(
            "SELECT * FROM fact_state_anomalies ORDER BY rolling_z_score DESC, arrival_date DESC", conn
        )
        seasonality_df = pd.read_sql_query("SELECT * FROM mart_quarterly_seasonality", conn)
    finally:
        conn.close()

    wb = openpyxl.Workbook()

    ws_exec = wb.active
    ws_exec.title = "Executive Summary"
    ws_exec.views.sheetView[0].showGridLines = True

    ws_exec["A1"] = "AgriPrice — Regional Commodity Volatility & Procurement Planning Workbook"
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A2"] = "Standardized Indian Mandi Wholesale Analytics (INR/Quintal) | Jan 2024 – Sep 2026"
    ws_exec["A2"].font = BODY_FONT

    ws_exec["A4"] = "Pipeline & Detection KPIs"
    ws_exec["A4"].font = SECTION_FONT
    kpi_rows = [
        ["Raw Mandi Records Ingested", etl_stats["raw_rows"]],
        ["Clean Standardized Records (INR/Quintal)", etl_stats["clean_rows"]],
        ["Duplicate Submissions Removed", etl_stats["duplicates_removed"]],
        ["Crop Taxonomy Aliases Standardized", etl_stats["taxonomy_aliases_resolved"]],
        ["Unit Mismatches Converted to Quintal", etl_stats["unit_mismatches_converted"]],
        ["Min/Max Bound Inversions Repaired", etl_stats["min_max_swaps_repaired"]],
        ["Missing Modal Prices Imputed", etl_stats["modal_imputed_total"]],
        ["Flagged State-Level Price Spikes (Z-Score / IQR)", analytics_stats["total_spikes_flagged"]],
        ["Spikes Confirmed by Both Z-Score & IQR", analytics_stats["zscore_and_iqr_confirmed_spikes"]],
        ["Highest Regional Dispersion Commodity", analytics_stats["highest_regional_spread_commodity"]],
    ]
    last_kpi_row = _style_table(ws_exec, 5, ["Metric", "Value"], kpi_rows)
    ws_exec.freeze_panes = "A6"

    arb_start = last_kpi_row + 2
    ws_exec.cell(row=arb_start, column=1, value="Regional Arbitrage & Procurement Highlights by Commodity").font = SECTION_FONT
    arb_rows = []
    for comm, grp in comparator_df.groupby("commodity", sort=True):
        low_row = grp.loc[grp["avg_modal_qtl"].idxmin()]
        high_row = grp.loc[grp["avg_modal_qtl"].idxmax()]
        spread = round(float(high_row["avg_modal_qtl"] - low_row["avg_modal_qtl"]), 2)
        spread_pct = round(spread * 100.0 / float(low_row["avg_modal_qtl"]), 2)
        arb_rows.append(
            [
                comm,
                str(low_row["produce_category"]),
                str(low_row["state"]),
                float(low_row["avg_modal_qtl"]),
                str(high_row["state"]),
                float(high_row["avg_modal_qtl"]),
                spread,
                spread_pct,
                str(low_row["best_procurement_quarter"]),
            ]
        )
    _style_table(
        ws_exec,
        arb_start + 1,
        [
            "Commodity",
            "Category",
            "Lowest-Cost Source State",
            "Source Avg (INR/Qtl)",
            "Highest-Priced State",
            "Dest Avg (INR/Qtl)",
            "Regional Spread (INR/Qtl)",
            "Spread %",
            "Best Buy Quarter",
        ],
        arb_rows,
        currency_cols={4, 6, 7},
        pct_cols={8},
    )
    _auto_fit_columns(ws_exec)

    ws_comp = wb.create_sheet("Procurement Comparator")
    ws_comp["A1"] = "State-by-Commodity Procurement Comparator"
    ws_comp["A1"].font = TITLE_FONT
    comp_headers = [
        "Commodity",
        "Category",
        "State",
        "Avg Modal (INR/Qtl)",
        "Median Modal (INR/Qtl)",
        "P25 (INR/Qtl)",
        "P75 (INR/Qtl)",
        "Volatility CV%",
        "Spikes Flagged",
        "Best Buy Quarter",
        "Best Qtr Avg",
        "Peak Risk Quarter",
        "Peak Qtr Avg",
        "Spread vs National %",
        "Arrivals (Tonnes)",
    ]
    comp_rows = comparator_df[
        [
            "commodity",
            "produce_category",
            "state",
            "avg_modal_qtl",
            "median_modal_qtl",
            "p25_modal_qtl",
            "p75_modal_qtl",
            "volatility_cv_pct",
            "spike_count",
            "best_procurement_quarter",
            "best_quarter_avg_qtl",
            "peak_risk_quarter",
            "peak_quarter_avg_qtl",
            "spread_vs_national_pct",
            "total_arrivals_tonnes",
        ]
    ].values.tolist()
    _style_table(
        ws_comp,
        3,
        comp_headers,
        comp_rows,
        currency_cols={4, 5, 6, 7, 11, 13},
        pct_cols={8, 14},
    )
    ws_comp.freeze_panes = "A4"
    _auto_fit_columns(ws_comp)

    # uses live Excel formulas so freight/lot size assumptions can be tweaked directly
    ws_plan = wb.create_sheet("Margin & Timing Planner")
    ws_plan["A1"] = "Inter-State Procurement Margin & Timing Calculator (Live Formulas)"
    ws_plan["A1"].font = TITLE_FONT
    ws_plan["A2"] = "Adjust Freight & Handling (Column F) or Lot Size (Column G) to model net procurement margin."
    ws_plan["A2"].font = BODY_FONT

    plan_headers = [
        "Commodity",
        "Optimal Source State",
        "Target Destination State",
        "Best Buy Qtr Avg (INR/Qtl)",
        "Dest Avg Price (INR/Qtl)",
        "Freight & Handling (INR/Qtl)",
        "Lot Size (Quintals)",
        "Gross Spread (INR/Qtl)",
        "Net Margin (INR/Qtl)",
        "Net Margin %",
        "Total Lot Profit (INR)",
        "Procurement Decision",
    ]
    for col_idx, header in enumerate(plan_headers, start=1):
        c = ws_plan.cell(row=4, column=col_idx, value=header)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = THIN_BORDER
    ws_plan.row_dimensions[4].height = 28

    for idx, (comm, grp) in enumerate(comparator_df.groupby("commodity", sort=True), start=5):
        low_row = grp.loc[grp["best_quarter_avg_qtl"].idxmin()]
        high_row = grp.loc[grp["avg_modal_qtl"].idxmax()]
        freight_est = 240.0 if low_row["produce_category"] in {"Bulbs & Tubers", "Vegetables"} else 185.0
        lot_qtl = 250

        vals = [
            comm,
            str(low_row["state"]),
            str(high_row["state"]),
            float(low_row["best_quarter_avg_qtl"]),
            float(high_row["avg_modal_qtl"]),
            freight_est,
            lot_qtl,
            f"=E{idx}-D{idx}",
            f"=H{idx}-F{idx}",
            f"=IF(D{idx}>0, I{idx}/D{idx}, 0)",
            f"=I{idx}*G{idx}",
            f'=IF(J{idx}>=0.12, "LOCK CONTRACT", IF(J{idx}>=0.05, "OPPORTUNISTIC", "HOLD / LOCAL"))',
        ]
        for col_idx, val in enumerate(vals, start=1):
            cell = ws_plan.cell(row=idx, column=col_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if col_idx in {4, 5, 6, 8, 9, 11}:
                cell.number_format = "₹#,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx == 10:
                cell.number_format = "0.00%"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx == 7:
                cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            if col_idx == 12:
                cell.fill = GOOD_FILL
                cell.font = BOLD_FONT

    ws_plan.freeze_panes = "A5"
    _auto_fit_columns(ws_plan)

    ws_spikes = wb.create_sheet("Flagged State Spikes")
    ws_spikes["A1"] = "Abnormal State-Level Price Spikes (Rolling Z-Score & IQR)"
    ws_spikes["A1"].font = TITLE_FONT
    spike_headers = [
        "Arrival Date",
        "State",
        "Commodity",
        "Category",
        "Quarter",
        "Modal Price (INR/Qtl)",
        "21D Rolling Mean",
        "Rolling Z-Score",
        "IQR Upper Fence",
        "% Above Mean",
        "Detection Method",
    ]
    spike_rows = anomalies_df[
        [
            "arrival_date",
            "state",
            "commodity",
            "produce_category",
            "quarter",
            "modal_price_qtl",
            "rolling_mean_qtl",
            "rolling_z_score",
            "iqr_upper_fence_qtl",
            "pct_above_rolling_mean",
            "detection_method",
        ]
    ].values.tolist()
    _style_table(
        ws_spikes,
        3,
        spike_headers,
        spike_rows,
        currency_cols={6, 7, 9},
        pct_cols={10},
    )
    ws_spikes.freeze_panes = "A4"
    _auto_fit_columns(ws_spikes)

    ws_seas = wb.create_sheet("Quarterly Seasonality")
    ws_seas["A1"] = "Quarterly Seasonality Decomposition Across Produce Categories"
    ws_seas["A1"].font = TITLE_FONT
    seas_headers = [
        "Category",
        "Commodity",
        "Quarter",
        "Avg Modal (INR/Qtl)",
        "Seasonal Index",
        "Trend Baseline (INR/Qtl)",
        "Quarterly Volatility CV%",
        "Observation Days",
    ]
    seas_rows = seasonality_df[
        [
            "produce_category",
            "commodity",
            "quarter",
            "avg_modal_qtl",
            "seasonal_index",
            "trend_mean_qtl",
            "quarterly_volatility_cv",
            "observation_days",
        ]
    ].values.tolist()
    _style_table(
        ws_seas,
        3,
        seas_headers,
        seas_rows,
        currency_cols={4, 6},
        pct_cols={7},
    )
    ws_seas.freeze_panes = "A4"
    _auto_fit_columns(ws_seas)

    wb.save(output_path)
    return output_path

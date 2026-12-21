from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd

from .config import (
    DB_PATH,
    PROCESSED_DIR,
    RAW_CSV_PATH,
    SQL_DIR,
    ensure_directories,
    load_taxonomy_config,
)


def _execute_sql_file(conn: sqlite3.Connection, sql_path: Path) -> None:
    script = sql_path.read_text(encoding="utf-8")
    conn.executescript(script)


def _log_audit(conn: sqlite3.Connection, step_name: str, count: int, notes: str) -> None:
    conn.execute(
        """
        INSERT INTO etl_audit_log (step_name, records_affected, notes, executed_at)
        VALUES (?, ?, ?, ?)
        """,
        (step_name, int(count), notes, datetime.now(timezone.utc).isoformat()),
    )


def run_etl(
    raw_csv_path: Path = RAW_CSV_PATH,
    db_path: Path = DB_PATH,
) -> Dict[str, int]:
    ensure_directories()
    taxonomy = load_taxonomy_config()

    raw_df = pd.read_csv(raw_csv_path)
    raw_rows = len(raw_df)

    non_quintal_mask = ~raw_df["unit_raw"].astype(str).str.strip().str.lower().isin(
        {"rs./quintal", "rs/quintal", "inr/qtl", "quintal", "qtl"}
    )
    canonical_set = {v["canonical"] for v in taxonomy.commodity_aliases.values()}
    alias_fixed_mask = ~raw_df["commodity_raw"].astype(str).str.strip().isin(canonical_set)

    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        _execute_sql_file(conn, SQL_DIR / "01_schema.sql")

        tax_rows = [
            (alias.lower(), meta["canonical"], meta["category"])
            for alias, meta in taxonomy.commodity_aliases.items()
        ]
        conn.executemany(
            "INSERT INTO dim_commodity_taxonomy (alias_lower, canonical_commodity, produce_category) VALUES (?, ?, ?)",
            tax_rows,
        )
        unit_rows = [(u.lower(), float(mult)) for u, mult in taxonomy.unit_multipliers.items()]
        conn.executemany(
            "INSERT INTO dim_unit_conversion (unit_lower, multiplier_to_quintal) VALUES (?, ?)",
            unit_rows,
        )

        raw_df.to_sql("raw_mandi_prices", conn, if_exists="append", index=False)
        _log_audit(conn, "ingest_raw_csv", raw_rows, f"Loaded from {raw_csv_path.name}")

        _execute_sql_file(conn, SQL_DIR / "02_clean_and_standardize.sql")

        clean_df = pd.read_sql_query("SELECT * FROM fact_mandi_prices_clean", conn)
        pre_dedup_count = len(clean_df)

        # Keep observed rows ahead of imputed ones when dropping duplicates
        flag_priority = {
            "OBSERVED": 0,
            "IMPUTED_MIDPOINT": 1,
            "IMPUTED_BOUND": 2,
            "NEEDS_SERIES_IMPUTATION": 3,
        }
        clean_df["_prio"] = clean_df["imputation_flag"].map(flag_priority).fillna(4)
        clean_df = clean_df.sort_values(
            ["_prio", "arrivals_tonnes", "raw_id"], ascending=[True, False, True]
        )
        dedup_keys = ["state", "district", "market", "commodity", "variety", "arrival_date"]
        clean_df = clean_df.drop_duplicates(subset=dedup_keys, keep="first").drop(columns=["_prio"])
        duplicates_removed = pre_dedup_count - len(clean_df)

        # 14-day rolling state median fallback when all price fields are missing
        clean_df["arrival_dt"] = pd.to_datetime(clean_df["arrival_date"])
        clean_df = clean_df.sort_values(["state", "commodity", "arrival_dt"]).reset_index(drop=True)

        needs_series_mask = clean_df["modal_price_qtl"] <= 0
        valid_series = clean_df["modal_price_qtl"].where(~needs_series_mask, np.nan)

        rolling_state_med = valid_series.groupby(
            [clean_df["state"], clean_df["commodity"]]
        ).transform(lambda s: s.rolling(window=14, min_periods=1).median().ffill().bfill())

        overall_comm_med = valid_series.groupby(clean_df["commodity"]).transform("median")
        imputed_vals = rolling_state_med.fillna(overall_comm_med).round(2)

        series_imputed_count = int(needs_series_mask.sum())
        clean_df.loc[needs_series_mask, "modal_price_qtl"] = imputed_vals.loc[needs_series_mask]
        clean_df.loc[needs_series_mask, "imputation_flag"] = "IMPUTED_SERIES_MEDIAN"

        missing_min = clean_df["min_price_qtl"].isna()
        missing_max = clean_df["max_price_qtl"].isna()
        clean_df.loc[missing_min, "min_price_qtl"] = (
            clean_df.loc[missing_min, "modal_price_qtl"] * 0.92
        ).round(2)
        clean_df.loc[missing_max, "max_price_qtl"] = (
            clean_df.loc[missing_max, "modal_price_qtl"] * 1.08
        ).round(2)

        clean_df["min_price_qtl"] = np.minimum(clean_df["min_price_qtl"], clean_df["modal_price_qtl"]).round(2)
        clean_df["max_price_qtl"] = np.maximum(clean_df["max_price_qtl"], clean_df["modal_price_qtl"]).round(2)

        clean_df = clean_df.drop(columns=["arrival_dt", "record_id"])
        conn.execute("DELETE FROM fact_mandi_prices_clean")
        clean_df.to_sql("fact_mandi_prices_clean", conn, if_exists="append", index=False)

        # SQLite lacks MEDIAN(), so overwrite state_daily with exact Pandas medians
        _execute_sql_file(conn, SQL_DIR / "03_analytical_marts.sql")

        state_daily = (
            clean_df.groupby(
                ["state", "commodity", "produce_category", "arrival_date", "year", "quarter", "month"],
                as_index=False,
            )
            .agg(
                mandi_count=("market", "nunique"),
                mean_modal_qtl=("modal_price_qtl", "mean"),
                median_modal_qtl=("modal_price_qtl", "median"),
                min_mandi_modal_qtl=("modal_price_qtl", "min"),
                max_mandi_modal_qtl=("modal_price_qtl", "max"),
                total_arrivals_tonnes=("arrivals_tonnes", "sum"),
            )
            .sort_values(["commodity", "state", "arrival_date"])
        )
        for col in (
            "mean_modal_qtl",
            "median_modal_qtl",
            "min_mandi_modal_qtl",
            "max_mandi_modal_qtl",
            "total_arrivals_tonnes",
        ):
            state_daily[col] = state_daily[col].round(2)

        conn.execute("DELETE FROM fact_state_daily_prices")
        state_daily.to_sql("fact_state_daily_prices", conn, if_exists="append", index=False)

        clean_df.to_csv(PROCESSED_DIR / "mandi_prices_clean.csv", index=False)

        midpoint_imputed = int((clean_df["imputation_flag"] == "IMPUTED_MIDPOINT").sum())
        bound_imputed = int((clean_df["imputation_flag"] == "IMPUTED_BOUND").sum())
        swaps_fixed = int((clean_df["price_fix_flag"] == "SWAPPED_MIN_MAX").sum())

        stats = {
            "raw_rows": int(raw_rows),
            "clean_rows": int(len(clean_df)),
            "duplicates_removed": int(duplicates_removed),
            "taxonomy_aliases_resolved": int(alias_fixed_mask.sum()),
            "unit_mismatches_converted": int(non_quintal_mask.sum()),
            "min_max_swaps_repaired": swaps_fixed,
            "modal_imputed_midpoint": midpoint_imputed,
            "modal_imputed_bound": bound_imputed,
            "modal_imputed_series": series_imputed_count,
            "modal_imputed_total": midpoint_imputed + bound_imputed + series_imputed_count,
            "state_daily_rows": int(len(state_daily)),
            "distinct_states": int(clean_df["state"].nunique()),
            "distinct_mandis": int(clean_df["market"].nunique()),
            "distinct_commodities": int(clean_df["commodity"].nunique()),
        }

        _log_audit(conn, "clean_and_deduplicate", len(clean_df), f"Removed {duplicates_removed} duplicates")
        _log_audit(conn, "build_state_daily_panel", len(state_daily), "Populated fact_state_daily_prices")
        conn.commit()
        return stats
    finally:
        conn.close()

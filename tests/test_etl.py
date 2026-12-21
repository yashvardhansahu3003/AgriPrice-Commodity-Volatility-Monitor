from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from agriprice.etl import run_etl


def test_etl_standardizes_taxonomy_units_and_imputations(tmp_path: Path) -> None:
    raw_csv = tmp_path / "raw_sample.csv"
    db_file = tmp_path / "test.db"

    sample = pd.DataFrame(
        [
            {
                "state_raw": "MH",
                "district_raw": "Nashik",
                "market_raw": "Lasalgaon",
                "commodity_raw": "Pyaz",
                "variety_raw": "Nasik Red",
                "grade_raw": "FAQ",
                "arrival_date_raw": "2025-01-10",
                "min_price_raw": 20.0,
                "max_price_raw": 28.0,
                "modal_price_raw": 24.5,
                "unit_raw": "Rs/Kg",
                "arrivals_tonnes": 120.0,
                "source_batch": "test",
            },
            # duplicate submission
            {
                "state_raw": "Maharashtra",
                "district_raw": "Nashik",
                "market_raw": "Lasalgaon",
                "commodity_raw": "Onion",
                "variety_raw": "Nasik Red",
                "grade_raw": "FAQ",
                "arrival_date_raw": "2025-01-10",
                "min_price_raw": 2000.0,
                "max_price_raw": 2800.0,
                "modal_price_raw": 2450.0,
                "unit_raw": "Rs./Quintal",
                "arrivals_tonnes": 110.0,
                "source_batch": "test",
            },
            {
                "state_raw": "Maharashtra",
                "district_raw": "Nashik",
                "market_raw": "Lasalgaon",
                "commodity_raw": "Onion Red",
                "variety_raw": "Nasik Red",
                "grade_raw": "FAQ",
                "arrival_date_raw": "2025-01-11",
                "min_price_raw": 500.0,
                "max_price_raw": 400.0,
                "modal_price_raw": None,
                "unit_raw": "Rs/20Kg",
                "arrivals_tonnes": 95.0,
                "source_batch": "test",
            },
            # triggers rolling series fallback
            {
                "state_raw": "Maharashtra",
                "district_raw": "Nashik",
                "market_raw": "Lasalgaon",
                "commodity_raw": "Onion",
                "variety_raw": "Nasik Red",
                "grade_raw": "FAQ",
                "arrival_date_raw": "2025-01-12",
                "min_price_raw": None,
                "max_price_raw": None,
                "modal_price_raw": 0.0,
                "unit_raw": "INR/Qtl",
                "arrivals_tonnes": 80.0,
                "source_batch": "test",
            },
        ]
    )
    sample.to_csv(raw_csv, index=False)

    stats = run_etl(raw_csv_path=raw_csv, db_path=db_file)
    assert stats["raw_rows"] == 4
    assert stats["duplicates_removed"] == 1
    assert stats["clean_rows"] == 3
    assert stats["min_max_swaps_repaired"] == 1

    conn = sqlite3.connect(db_file)
    try:
        clean = pd.read_sql_query(
            "SELECT * FROM fact_mandi_prices_clean ORDER BY arrival_date", conn
        )
    finally:
        conn.close()

    assert list(clean["commodity"].unique()) == ["Onion"]
    assert list(clean["state"].unique()) == ["Maharashtra"]
    assert clean.loc[0, "modal_price_qtl"] == 2450.0
    assert clean.loc[1, "modal_price_qtl"] == 2250.0
    assert clean.loc[1, "min_price_qtl"] == 2000.0
    assert clean.loc[1, "max_price_qtl"] == 2500.0
    assert clean.loc[1, "imputation_flag"] == "IMPUTED_MIDPOINT"
    assert clean.loc[2, "imputation_flag"] == "IMPUTED_SERIES_MEDIAN"
    assert clean.loc[2, "modal_price_qtl"] > 0

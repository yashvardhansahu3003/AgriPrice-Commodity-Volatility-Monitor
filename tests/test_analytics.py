from __future__ import annotations

import pandas as pd

from agriprice.analytics import (
    build_procurement_comparator,
    decompose_quarterly_seasonality,
    detect_state_anomalies,
)


def _make_panel() -> pd.DataFrame:
    dates = pd.date_range("2024-01-01", "2025-12-31", freq="3D")
    rows = []
    for dt in dates:
        q = f"Q{((dt.month - 1) // 3) + 1}"
        # single intentional spike in Oct 2025 for spike detection test
        seasonal = 2000.0 + (400.0 if q == "Q3" else (-250.0 if q == "Q1" else 0.0))
        if dt == pd.Timestamp("2025-10-10"):
            mh_price = seasonal * 1.95
        else:
            mh_price = seasonal
        rows.append(
            {
                "state": "Maharashtra",
                "commodity": "Onion",
                "produce_category": "Bulbs & Tubers",
                "arrival_date": dt.strftime("%Y-%m-%d"),
                "year": dt.year,
                "quarter": q,
                "month": dt.month,
                "mandi_count": 2,
                "mean_modal_qtl": mh_price,
                "median_modal_qtl": mh_price,
                "min_mandi_modal_qtl": mh_price * 0.95,
                "max_mandi_modal_qtl": mh_price * 1.05,
                "total_arrivals_tonnes": 300.0,
            }
        )
        rows.append(
            {
                "state": "Tamil Nadu",
                "commodity": "Onion",
                "produce_category": "Bulbs & Tubers",
                "arrival_date": dt.strftime("%Y-%m-%d"),
                "year": dt.year,
                "quarter": q,
                "month": dt.month,
                "mandi_count": 1,
                "mean_modal_qtl": seasonal * 1.18,
                "median_modal_qtl": seasonal * 1.18,
                "min_mandi_modal_qtl": seasonal * 1.12,
                "max_mandi_modal_qtl": seasonal * 1.24,
                "total_arrivals_tonnes": 120.0,
            }
        )
    return pd.DataFrame(rows)


def test_detect_state_anomalies_flags_spike() -> None:
    panel = _make_panel()
    anomalies = detect_state_anomalies(panel)
    assert not anomalies.empty
    mh_spikes = anomalies[
        (anomalies["state"] == "Maharashtra") & (anomalies["arrival_date"] == "2025-10-10")
    ]
    assert len(mh_spikes) == 1
    assert mh_spikes.iloc[0]["rolling_z_score"] >= 2.5
    assert mh_spikes.iloc[0]["detection_method"] == "Z-Score + IQR"


def test_seasonality_and_procurement_comparator() -> None:
    panel = _make_panel()
    anomalies = detect_state_anomalies(panel)
    seas = decompose_quarterly_seasonality(panel)
    comp = build_procurement_comparator(panel, anomalies)

    assert len(seas) == 4
    assert abs(seas["seasonal_index"].mean() - 1.0) < 1e-2

    mh_comp = comp[comp["state"] == "Maharashtra"].iloc[0]
    tn_comp = comp[comp["state"] == "Tamil Nadu"].iloc[0]
    assert mh_comp["avg_modal_qtl"] < tn_comp["avg_modal_qtl"]
    assert mh_comp["best_procurement_quarter"] == "Q1"
    assert mh_comp["peak_risk_quarter"] == "Q3"

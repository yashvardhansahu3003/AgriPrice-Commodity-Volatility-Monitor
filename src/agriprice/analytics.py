from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from statsmodels.tsa.seasonal import seasonal_decompose

from .config import DB_PATH


def detect_state_anomalies(
    state_daily: pd.DataFrame,
    z_threshold: float = 2.5,
    rolling_window: int = 21,
    iqr_window: int = 45,
    min_pct_above_mean: float = 15.0,
) -> pd.DataFrame:
    records: List[dict] = []

    for (state, commodity), grp in state_daily.groupby(["state", "commodity"], sort=True):
        g = grp.sort_values("arrival_date").reset_index(drop=True)
        prices = g["median_modal_qtl"].astype(float)

        # shift(1) so today's spike doesn't inflate its own baseline
        prior = prices.shift(1)
        roll_mean = prior.rolling(window=rolling_window, min_periods=10).mean()
        roll_std = prior.rolling(window=rolling_window, min_periods=10).std(ddof=1)

        q1 = prior.rolling(window=iqr_window, min_periods=14).quantile(0.25)
        q3 = prior.rolling(window=iqr_window, min_periods=14).quantile(0.75)
        iqr = q3 - q1
        iqr_upper = q3 + 1.5 * iqr
        iqr_lower = np.maximum(0.0, q1 - 1.5 * iqr)

        # floor std at 2% of mean for stable grains/pulses
        safe_std = np.maximum(roll_std, roll_mean * 0.02)
        z_scores = (prices - roll_mean) / safe_std
        pct_above = ((prices - roll_mean) / roll_mean) * 100.0

        valid_mask = roll_mean.notna() & iqr_upper.notna()
        z_spike = valid_mask & (z_scores >= z_threshold) & (pct_above >= min_pct_above_mean)
        iqr_spike = valid_mask & (prices > iqr_upper) & (pct_above >= min_pct_above_mean)
        spike_mask = z_spike | iqr_spike

        for idx in np.where(spike_mask)[0]:
            z_hit = bool(z_spike.iloc[idx])
            iqr_hit = bool(iqr_spike.iloc[idx])
            if z_hit and iqr_hit:
                method = "Z-Score + IQR"
            elif z_hit:
                method = "Rolling Z-Score"
            else:
                method = "IQR Upper Fence"

            row = g.iloc[idx]
            records.append(
                {
                    "state": state,
                    "commodity": commodity,
                    "produce_category": row["produce_category"],
                    "arrival_date": row["arrival_date"],
                    "year": int(row["year"]),
                    "quarter": row["quarter"],
                    "modal_price_qtl": round(float(prices.iloc[idx]), 2),
                    "rolling_mean_qtl": round(float(roll_mean.iloc[idx]), 2),
                    "rolling_std_qtl": round(float(safe_std.iloc[idx]), 2),
                    "rolling_z_score": round(float(z_scores.iloc[idx]), 2),
                    "iqr_upper_fence_qtl": round(float(iqr_upper.iloc[idx]), 2),
                    "iqr_lower_fence_qtl": round(float(iqr_lower.iloc[idx]), 2),
                    "anomaly_direction": "SPIKE",
                    "detection_method": method,
                    "pct_above_rolling_mean": round(float(pct_above.iloc[idx]), 2),
                }
            )

    anomalies_df = pd.DataFrame(records)
    if not anomalies_df.empty:
        anomalies_df = anomalies_df.sort_values(
            ["arrival_date", "rolling_z_score"], ascending=[False, False]
        ).reset_index(drop=True)
    return anomalies_df


def decompose_quarterly_seasonality(state_daily: pd.DataFrame) -> pd.DataFrame:
    rows: List[dict] = []

    for commodity, grp in state_daily.groupby("commodity", sort=True):
        category = str(grp["produce_category"].iloc[0])
        q_series = (
            grp.groupby(["year", "quarter"], as_index=False)
            .agg(
                avg_modal_qtl=("median_modal_qtl", "mean"),
                std_modal_qtl=("median_modal_qtl", "std"),
                obs_days=("arrival_date", "count"),
            )
            .sort_values(["year", "quarter"])
        )
        q_series["period_idx"] = pd.PeriodIndex(
            q_series["year"].astype(str) + q_series["quarter"], freq="Q"
        )
        q_series = q_series.set_index("period_idx").sort_index()

        # seasonal_decompose needs at least 2 full 4-quarter cycles
        if len(q_series) >= 8:
            decomp = seasonal_decompose(
                q_series["avg_modal_qtl"], model="multiplicative", period=4, extrapolate_trend="freq"
            )
            q_series["seasonal_factor"] = decomp.seasonal
            q_series["trend_val"] = decomp.trend
        else:
            overall_mean = q_series["avg_modal_qtl"].mean()
            q_series["seasonal_factor"] = q_series["avg_modal_qtl"] / overall_mean
            q_series["trend_val"] = overall_mean

        q_summary = (
            q_series.groupby("quarter", as_index=False)
            .agg(
                avg_modal_qtl=("avg_modal_qtl", "mean"),
                seasonal_index=("seasonal_factor", "mean"),
                trend_mean_qtl=("trend_val", "mean"),
                std_modal_qtl=("std_modal_qtl", "mean"),
                observation_days=("obs_days", "sum"),
            )
        )
        mean_idx = q_summary["seasonal_index"].mean()
        if mean_idx > 0:
            q_summary["seasonal_index"] = q_summary["seasonal_index"] / mean_idx

        for _, r in q_summary.iterrows():
            cv = (r["std_modal_qtl"] / r["avg_modal_qtl"]) * 100.0 if r["avg_modal_qtl"] > 0 else 0.0
            rows.append(
                {
                    "commodity": commodity,
                    "produce_category": category,
                    "quarter": r["quarter"],
                    "avg_modal_qtl": round(float(r["avg_modal_qtl"]), 2),
                    "seasonal_index": round(float(r["seasonal_index"]), 4),
                    "trend_mean_qtl": round(float(r["trend_mean_qtl"]), 2),
                    "quarterly_volatility_cv": round(float(cv), 2),
                    "observation_days": int(r["observation_days"]),
                }
            )

    return pd.DataFrame(rows).sort_values(["produce_category", "commodity", "quarter"]).reset_index(drop=True)


def build_procurement_comparator(
    state_daily: pd.DataFrame,
    anomalies_df: pd.DataFrame,
) -> pd.DataFrame:
    national_avgs = (
        state_daily.groupby("commodity")["median_modal_qtl"].mean().to_dict()
    )
    spike_counts = (
        anomalies_df.groupby(["commodity", "state"]).size().to_dict()
        if not anomalies_df.empty
        else {}
    )
    q_avgs = (
        state_daily.groupby(["commodity", "state", "quarter"])["median_modal_qtl"]
        .mean()
        .reset_index()
    )

    rows: List[dict] = []
    for (commodity, state), grp in state_daily.groupby(["commodity", "state"], sort=True):
        prices = grp["median_modal_qtl"].astype(float)
        avg_p = float(prices.mean())
        std_p = float(prices.std(ddof=1)) if len(prices) > 1 else 0.0
        cv_pct = (std_p / avg_p) * 100.0 if avg_p > 0 else 0.0
        nat_avg = float(national_avgs[commodity])
        spread_pct = ((avg_p - nat_avg) / nat_avg) * 100.0 if nat_avg > 0 else 0.0

        q_sub = q_avgs[(q_avgs["commodity"] == commodity) & (q_avgs["state"] == state)]
        best_row = q_sub.loc[q_sub["median_modal_qtl"].idxmin()]
        peak_row = q_sub.loc[q_sub["median_modal_qtl"].idxmax()]

        rows.append(
            {
                "commodity": commodity,
                "produce_category": str(grp["produce_category"].iloc[0]),
                "state": state,
                "avg_modal_qtl": round(avg_p, 2),
                "median_modal_qtl": round(float(prices.median()), 2),
                "p25_modal_qtl": round(float(prices.quantile(0.25)), 2),
                "p75_modal_qtl": round(float(prices.quantile(0.75)), 2),
                "price_std_qtl": round(std_p, 2),
                "volatility_cv_pct": round(cv_pct, 2),
                "spike_count": int(spike_counts.get((commodity, state), 0)),
                "best_procurement_quarter": str(best_row["quarter"]),
                "best_quarter_avg_qtl": round(float(best_row["median_modal_qtl"]), 2),
                "peak_risk_quarter": str(peak_row["quarter"]),
                "peak_quarter_avg_qtl": round(float(peak_row["median_modal_qtl"]), 2),
                "national_avg_qtl": round(nat_avg, 2),
                "spread_vs_national_pct": round(spread_pct, 2),
                "total_arrivals_tonnes": round(float(grp["total_arrivals_tonnes"].sum()), 2),
            }
        )

    return pd.DataFrame(rows).sort_values(["commodity", "avg_modal_qtl"]).reset_index(drop=True)


def run_analytics(db_path: Path = DB_PATH) -> Dict[str, object]:
    conn = sqlite3.connect(db_path)
    try:
        state_daily = pd.read_sql_query("SELECT * FROM fact_state_daily_prices", conn)

        anomalies_df = detect_state_anomalies(state_daily)
        seasonality_df = decompose_quarterly_seasonality(state_daily)
        comparator_df = build_procurement_comparator(state_daily, anomalies_df)

        conn.execute("DELETE FROM fact_state_anomalies")
        if not anomalies_df.empty:
            anomalies_df.to_sql("fact_state_anomalies", conn, if_exists="append", index=False)

        conn.execute("DELETE FROM mart_quarterly_seasonality")
        seasonality_df.to_sql("mart_quarterly_seasonality", conn, if_exists="append", index=False)

        conn.execute("DELETE FROM mart_procurement_comparator")
        comparator_df.to_sql("mart_procurement_comparator", conn, if_exists="append", index=False)

        conn.commit()

        both_methods = (
            int((anomalies_df["detection_method"] == "Z-Score + IQR").sum())
            if not anomalies_df.empty
            else 0
        )
        top_disp = (
            comparator_df.groupby("commodity")
            .agg(min_s=("avg_modal_qtl", "min"), max_s=("avg_modal_qtl", "max"))
        )
        top_disp["spread_pct"] = (top_disp["max_s"] - top_disp["min_s"]) * 100.0 / top_disp["min_s"]
        max_spread_comm = str(top_disp["spread_pct"].idxmax())
        max_spread_pct = round(float(top_disp["spread_pct"].max()), 2)

        return {
            "total_spikes_flagged": int(len(anomalies_df)),
            "zscore_and_iqr_confirmed_spikes": both_methods,
            "seasonality_rows": int(len(seasonality_df)),
            "comparator_state_commodity_pairs": int(len(comparator_df)),
            "highest_regional_spread_commodity": max_spread_comm,
            "highest_regional_spread_pct": max_spread_pct,
        }
    finally:
        conn.close()

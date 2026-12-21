from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import CHARTS_DIR, DB_PATH, ensure_directories


def _save_dispersion_chart(comparator_df: pd.DataFrame, out_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.2), dpi=180)
    for ax, comm in zip(axes, ["Onion", "Tomato"]):
        sub = comparator_df[comparator_df["commodity"] == comm].sort_values("avg_modal_qtl")
        colors = [
            "#1B4332" if s < -3 else ("#B91C1C" if s > 5 else "#2D6A4F")
            for s in sub["spread_vs_national_pct"]
        ]
        y_pos = np.arange(len(sub))
        err_low = (sub["median_modal_qtl"] - sub["p25_modal_qtl"]).clip(lower=0)
        err_high = (sub["p75_modal_qtl"] - sub["median_modal_qtl"]).clip(lower=0)

        ax.barh(y_pos, sub["median_modal_qtl"], color=colors, alpha=0.92, height=0.68)
        ax.errorbar(
            sub["median_modal_qtl"],
            y_pos,
            xerr=[err_low, err_high],
            fmt="none",
            ecolor="#374151",
            elinewidth=1.4,
            capsize=3,
        )
        ax.set_yticks(y_pos)
        ax.set_yticklabels(sub["state"], fontsize=9)
        ax.set_xlabel("Wholesale Modal Price (INR/Quintal)", fontsize=9.5)
        ax.set_title(f"{comm} — Regional Dispersion & IQR Bands", fontsize=11, fontweight="bold", color="#1B4332")
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle(
        "Regional Price Dispersion Across Producing & Consuming States",
        fontsize=13,
        fontweight="bold",
        color="#1F2933",
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def _save_spike_monitor_chart(
    state_daily: pd.DataFrame, anomalies_df: pd.DataFrame, out_path: Path
) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(13.5, 7.2), dpi=180, sharex=True)
    panels = [
        ("Onion", ["Maharashtra", "Karnataka"]),
        ("Tomato", ["Uttar Pradesh", "Karnataka"]),
    ]

    for ax, (comm, focus_states) in zip(axes, panels):
        sub_daily = state_daily[state_daily["commodity"] == comm].copy()
        sub_daily["dt"] = pd.to_datetime(sub_daily["arrival_date"])
        nat = sub_daily.groupby("dt", as_index=False)["median_modal_qtl"].median().sort_values("dt")
        ax.plot(nat["dt"], nat["median_modal_qtl"], color="#1F2937", linewidth=1.8, label="National Median")

        palette = ["#2D6A4F", "#2563EB"]
        for st, col in zip(focus_states, palette):
            st_df = sub_daily[sub_daily["state"] == st].sort_values("dt")
            ax.plot(st_df["dt"], st_df["median_modal_qtl"], color=col, linewidth=1.2, alpha=0.85, linestyle="--", label=st)

        sub_anom = anomalies_df[
            (anomalies_df["commodity"] == comm) & (anomalies_df["state"].isin(focus_states))
        ].copy()
        if not sub_anom.empty:
            sub_anom["dt"] = pd.to_datetime(sub_anom["arrival_date"])
            ax.scatter(
                sub_anom["dt"],
                sub_anom["modal_price_qtl"],
                color="#DC2626",
                marker="D",
                s=34,
                zorder=5,
                edgecolors="white",
                linewidths=0.6,
                label="Flagged Spike (Z-Score / IQR)",
            )

        ax.set_ylabel("Modal Price (INR/Qtl)", fontsize=9.5)
        ax.set_title(f"{comm} — State Price Trajectory & Flagged Supply Shocks", fontsize=11, fontweight="bold", color="#1B4332")
        ax.legend(loc="upper left", ncol=4, fontsize=8.5, frameon=True)
        ax.grid(True, linestyle="--", alpha=0.3)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    axes[-1].xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def _save_seasonality_heatmap(seasonality_df: pd.DataFrame, out_path: Path) -> None:
    pivot = seasonality_df.pivot(index="commodity", columns="quarter", values="seasonal_index")[
        ["Q1", "Q2", "Q3", "Q4"]
    ]
    swing = (pivot.max(axis=1) - pivot.min(axis=1)).sort_values(ascending=True)
    pivot = pivot.loc[swing.index]

    fig, ax = plt.subplots(figsize=(9.5, 6.4), dpi=180)
    vals = pivot.to_numpy()
    im = ax.imshow(vals, cmap="RdYlGn_r", aspect="auto", vmin=0.72, vmax=1.28)

    ax.set_xticks(np.arange(4))
    ax.set_xticklabels(["Q1 (Jan–Mar)", "Q2 (Apr–Jun)", "Q3 (Jul–Sep)", "Q4 (Oct–Dec)"], fontsize=9.5)
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_yticklabels(pivot.index.tolist(), fontsize=9.5)

    for i in range(vals.shape[0]):
        for j in range(vals.shape[1]):
            v = vals[i, j]
            text_color = "#FFFFFF" if (v < 0.80 or v > 1.18) else "#111827"
            ax.text(j, i, f"{v:.2f}x", ha="center", va="center", color=text_color, fontsize=9, fontweight="bold")

    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cbar.set_label("Seasonal Index (1.00 = Annual Baseline)", fontsize=9)
    ax.set_title(
        "Quarterly Seasonality Decomposition (Q1–Q4) Across Staple Produce",
        fontsize=12,
        fontweight="bold",
        color="#1B4332",
        pad=12,
    )
    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def _save_volatility_matrix(comparator_df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=180)
    cat_colors = {
        "Bulbs & Tubers": "#1B4332",
        "Vegetables": "#DC2626",
        "Cereals": "#2563EB",
        "Pulses": "#D97706",
        "Oilseeds & Spices": "#7C3AED",
    }

    for category, grp in comparator_df.groupby("produce_category", sort=True):
        sizes = (grp["spike_count"].clip(lower=1) * 8 + 38).clip(upper=320)
        ax.scatter(
            grp["volatility_cv_pct"],
            grp["spread_vs_national_pct"],
            s=sizes,
            color=cat_colors.get(category, "#4B5563"),
            alpha=0.78,
            edgecolors="#FFFFFF",
            linewidths=0.9,
            label=category,
        )

    ax.axhline(0, color="#6B7280", linestyle="--", linewidth=1.1)
    ax.set_xlabel("Price Volatility (Coefficient of Variation %)", fontsize=10)
    ax.set_ylabel("State Price Spread vs National Average (%)", fontsize=10)
    ax.set_title(
        "Procurement Risk vs Cost Advantage (Bubble Size = Flagged Price Spikes)",
        fontsize=12,
        fontweight="bold",
        color="#1B4332",
    )
    ax.legend(loc="upper right", frameon=True, fontsize=9)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight", dpi=180)
    plt.close(fig)


def generate_static_charts(
    db_path: Path = DB_PATH,
    charts_dir: Path = CHARTS_DIR,
) -> Dict[str, Path]:
    ensure_directories()
    conn = sqlite3.connect(db_path)
    try:
        state_daily = pd.read_sql_query("SELECT * FROM fact_state_daily_prices", conn)
        anomalies_df = pd.read_sql_query("SELECT * FROM fact_state_anomalies", conn)
        seasonality_df = pd.read_sql_query("SELECT * FROM mart_quarterly_seasonality", conn)
        comparator_df = pd.read_sql_query("SELECT * FROM mart_procurement_comparator", conn)
    finally:
        conn.close()

    outputs = {
        "dispersion": charts_dir / "01_regional_dispersion.png",
        "spikes": charts_dir / "02_spike_monitor.png",
        "seasonality": charts_dir / "03_quarterly_seasonality.png",
        "volatility": charts_dir / "04_volatility_risk_matrix.png",
    }

    _save_dispersion_chart(comparator_df, outputs["dispersion"])
    _save_spike_monitor_chart(state_daily, anomalies_df, outputs["spikes"])
    _save_seasonality_heatmap(seasonality_df, outputs["seasonality"])
    _save_volatility_matrix(comparator_df, outputs["volatility"])
    return outputs

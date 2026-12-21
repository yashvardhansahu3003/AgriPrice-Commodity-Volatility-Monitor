from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict

import pandas as pd
import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder

from .config import DB_PATH, REPORTS_DIR, ensure_directories


def _build_dispersion_figure(comparator_df: pd.DataFrame) -> go.Figure:
    commodities = sorted(comparator_df["commodity"].unique().tolist())
    fig = go.Figure()

    for idx, comm in enumerate(commodities):
        sub = comparator_df[comparator_df["commodity"] == comm].sort_values("avg_modal_qtl")
        visible = idx == 0

        # IQR whiskers (P25–P75) around state median
        err_plus = (sub["p75_modal_qtl"] - sub["median_modal_qtl"]).clip(lower=0).round(2)
        err_minus = (sub["median_modal_qtl"] - sub["p25_modal_qtl"]).clip(lower=0).round(2)

        colors = [
            "#1B4332" if s < -3 else ("#B91C1C" if s > 5 else "#2D6A4F")
            for s in sub["spread_vs_national_pct"]
        ]

        fig.add_trace(
            go.Bar(
                name=comm,
                x=sub["state"],
                y=sub["median_modal_qtl"],
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=err_plus,
                    arrayminus=err_minus,
                    color="#4B5563",
                    thickness=1.6,
                    width=5,
                ),
                marker_color=colors,
                visible=visible,
                customdata=sub[
                    [
                        "avg_modal_qtl",
                        "volatility_cv_pct",
                        "spike_count",
                        "best_procurement_quarter",
                        "best_quarter_avg_qtl",
                        "spread_vs_national_pct",
                    ]
                ].to_numpy(),
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Median Price: ₹%{y:,.0f}/Qtl<br>"
                    "Mean Price: ₹%{customdata[0]:,.0f}/Qtl<br>"
                    "Volatility (CV): %{customdata[1]:.2f}%<br>"
                    "Flagged Spikes: %{customdata[2]}<br>"
                    "Best Buy Window: %{customdata[3]} (₹%{customdata[4]:,.0f}/Qtl)<br>"
                    "Spread vs National: %{customdata[5]:+.2f}%<extra></extra>"
                ),
            )
        )

    buttons = []
    for idx, comm in enumerate(commodities):
        vis = [i == idx for i in range(len(commodities))]
        buttons.append(
            dict(
                label=comm,
                method="update",
                args=[
                    {"visible": vis},
                    {
                        "title": f"Regional Price Dispersion & IQR Bands — {comm} (INR/Quintal)"
                    },
                ],
            )
        )

    fig.update_layout(
        title=f"Regional Price Dispersion & IQR Bands — {commodities[0]} (INR/Quintal)",
        xaxis_title="Reporting State (Sorted Lowest to Highest Landed Cost)",
        yaxis_title="Wholesale Modal Price (INR/Quintal)",
        template="plotly_white",
        height=470,
        margin=dict(t=80, l=65, r=30, b=60),
        updatemenus=[
            dict(
                active=0,
                buttons=buttons,
                x=1.0,
                xanchor="right",
                y=1.18,
                yanchor="top",
                bgcolor="#F3F4F6",
                bordercolor="#D1D5DB",
            )
        ],
    )
    return fig


def _build_anomaly_timeline_figure(
    state_daily: pd.DataFrame, anomalies_df: pd.DataFrame
) -> go.Figure:
    commodities = sorted(state_daily["commodity"].unique().tolist())
    fig = go.Figure()

    trace_counts_per_comm = []
    for idx, comm in enumerate(commodities):
        sub_daily = state_daily[state_daily["commodity"] == comm]
        sub_anom = anomalies_df[anomalies_df["commodity"] == comm]
        visible = idx == 0

        nat_series = (
            sub_daily.groupby("arrival_date", as_index=False)["median_modal_qtl"]
            .median()
            .sort_values("arrival_date")
        )
        fig.add_trace(
            go.Scatter(
                x=nat_series["arrival_date"],
                y=nat_series["median_modal_qtl"],
                mode="lines",
                name="National Median",
                line=dict(color="#1F2937", width=2.2),
                visible=visible,
                hovertemplate="Date: %{x}<br>National Median: ₹%{y:,.0f}/Qtl<extra></extra>",
            )
        )
        n_traces = 1

        top_states = (
            sub_anom["state"].value_counts().head(3).index.tolist()
            if not sub_anom.empty
            else sub_daily["state"].unique()[:3].tolist()
        )
        palette = ["#2D6A4F", "#2563EB", "#D97706"]
        for s_idx, st in enumerate(top_states):
            st_df = sub_daily[sub_daily["state"] == st].sort_values("arrival_date")
            fig.add_trace(
                go.Scatter(
                    x=st_df["arrival_date"],
                    y=st_df["median_modal_qtl"],
                    mode="lines",
                    name=st,
                    line=dict(color=palette[s_idx % len(palette)], width=1.4, dash="dot"),
                    opacity=0.8,
                    visible=visible,
                    hovertemplate=f"<b>{st}</b><br>Date: %{{x}}<br>Modal: ₹%{{y:,.0f}}/Qtl<extra></extra>",
                )
            )
            n_traces += 1

        if not sub_anom.empty:
            fig.add_trace(
                go.Scatter(
                    x=sub_anom["arrival_date"],
                    y=sub_anom["modal_price_qtl"],
                    mode="markers",
                    name="Flagged Spike",
                    marker=dict(
                        color="#DC2626",
                        size=8,
                        symbol="diamond",
                        line=dict(color="#FFFFFF", width=1),
                    ),
                    visible=visible,
                    customdata=sub_anom[
                        ["state", "rolling_z_score", "pct_above_rolling_mean", "detection_method"]
                    ].to_numpy(),
                    hovertemplate=(
                        "<b>SPIKE: %{customdata[0]}</b><br>"
                        "Date: %{x}<br>"
                        "Modal Price: ₹%{y:,.0f}/Qtl<br>"
                        "Rolling Z-Score: %{customdata[1]:.2f}<br>"
                        "+%{customdata[2]:.1f}% vs 21D Mean<br>"
                        "Method: %{customdata[3]}<extra></extra>"
                    ),
                )
            )
            n_traces += 1

        trace_counts_per_comm.append(n_traces)

    buttons = []
    offset = 0
    total_traces = sum(trace_counts_per_comm)
    for idx, comm in enumerate(commodities):
        count = trace_counts_per_comm[idx]
        vis = [False] * total_traces
        for j in range(offset, offset + count):
            vis[j] = True
        offset += count
        buttons.append(
            dict(
                label=comm,
                method="update",
                args=[
                    {"visible": vis},
                    {"title": f"State-Level Price Spike Monitor (Z-Score & IQR) — {comm}"},
                ],
            )
        )

    fig.update_layout(
        title=f"State-Level Price Spike Monitor (Z-Score & IQR) — {commodities[0]}",
        xaxis_title="Arrival Date",
        yaxis_title="Modal Price (INR/Quintal)",
        template="plotly_white",
        height=470,
        margin=dict(t=80, l=65, r=30, b=55),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        updatemenus=[
            dict(
                active=0,
                buttons=buttons,
                x=1.0,
                xanchor="right",
                y=1.18,
                yanchor="top",
                bgcolor="#F3F4F6",
                bordercolor="#D1D5DB",
            )
        ],
    )
    return fig


def _build_seasonality_heatmap(seasonality_df: pd.DataFrame) -> go.Figure:
    pivot = seasonality_df.pivot(
        index="commodity", columns="quarter", values="seasonal_index"
    )[["Q1", "Q2", "Q3", "Q4"]]

    swing = (pivot.max(axis=1) - pivot.min(axis=1)).sort_values(ascending=True)
    pivot = pivot.loc[swing.index]

    fig = go.Figure(
        data=go.Heatmap(
            z=pivot.to_numpy(),
            x=["Q1 (Jan–Mar)", "Q2 (Apr–Jun)", "Q3 (Jul–Sep)", "Q4 (Oct–Dec)"],
            y=pivot.index.tolist(),
            colorscale=[
                [0.0, "#1B4332"],
                [0.35, "#74C69D"],
                [0.5, "#F9FAFB"],
                [0.75, "#FCA5A5"],
                [1.0, "#B91C1C"],
            ],
            zmid=1.0,
            text=[[f"{val:.2f}x" for val in row] for row in pivot.to_numpy()],
            texttemplate="%{text}",
            colorbar=dict(title="Seasonal Index<br>(1.00 = Baseline)"),
            hovertemplate=(
                "Commodity: %{y}<br>"
                "Quarter: %{x}<br>"
                "Seasonal Index: %{z:.3f}x<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title="Decomposed Quarterly Seasonality Index (Q1–Q4) Across Staple Categories",
        xaxis_title="Procurement Quarter",
        yaxis_title="Commodity (Ordered by Seasonal Amplitude)",
        template="plotly_white",
        height=490,
        margin=dict(t=70, l=160, r=40, b=55),
    )
    return fig


def _build_volatility_matrix(comparator_df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for category, grp in comparator_df.groupby("produce_category", sort=True):
        fig.add_trace(
            go.Scatter(
                x=grp["volatility_cv_pct"],
                y=grp["spread_vs_national_pct"],
                mode="markers",
                name=category,
                marker=dict(
                    size=(grp["spike_count"].clip(lower=1) * 1.4 + 7).clip(upper=30),
                    opacity=0.82,
                    line=dict(color="#FFFFFF", width=1),
                ),
                customdata=grp[
                    ["commodity", "state", "avg_modal_qtl", "spike_count", "best_procurement_quarter"]
                ].to_numpy(),
                hovertemplate=(
                    "<b>%{customdata[0]} — %{customdata[1]}</b><br>"
                    "Avg Modal: ₹%{customdata[2]:,.0f}/Qtl<br>"
                    "Volatility (CV): %{x:.2f}%<br>"
                    "Spread vs National: %{y:+.2f}%<br>"
                    "Flagged Spikes: %{customdata[3]}<br>"
                    "Best Quarter: %{customdata[4]}<extra></extra>"
                ),
            )
        )

    fig.add_hline(y=0, line_dash="dash", line_color="#9CA3AF")
    fig.update_layout(
        title="Supply-Chain Risk vs Cost Advantage (Spread vs National Avg vs Price Volatility CV%)",
        xaxis_title="Price Volatility (Coefficient of Variation %)",
        yaxis_title="Price Spread vs National Average (%)",
        template="plotly_white",
        height=470,
        margin=dict(t=70, l=65, r=30, b=55),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    return fig


def generate_plotly_dashboard(
    etl_stats: Dict[str, int],
    analytics_stats: Dict[str, object],
    db_path: Path = DB_PATH,
    output_path: Path = REPORTS_DIR / "agriprice_dashboard.html",
) -> Path:
    ensure_directories()
    conn = sqlite3.connect(db_path)
    try:
        state_daily = pd.read_sql_query("SELECT * FROM fact_state_daily_prices", conn)
        anomalies_df = pd.read_sql_query("SELECT * FROM fact_state_anomalies", conn)
        seasonality_df = pd.read_sql_query("SELECT * FROM mart_quarterly_seasonality", conn)
        comparator_df = pd.read_sql_query("SELECT * FROM mart_procurement_comparator", conn)
    finally:
        conn.close()

    fig_disp = _build_dispersion_figure(comparator_df)
    fig_anom = _build_anomaly_timeline_figure(state_daily, anomalies_df)
    fig_seas = _build_seasonality_heatmap(seasonality_df)
    fig_risk = _build_volatility_matrix(comparator_df)

    top_spikes = (
        anomalies_df.sort_values(["rolling_z_score", "arrival_date"], ascending=[False, False])
        .head(15)
    )
    spike_rows_html = "\n".join(
        f"<tr>"
        f"<td>{r['arrival_date']}</td>"
        f"<td>{r['state']}</td>"
        f"<td>{r['commodity']}</td>"
        f"<td>₹{r['modal_price_qtl']:,.0f}</td>"
        f"<td>₹{r['rolling_mean_qtl']:,.0f}</td>"
        f"<td><span class='badge badge-red'>{r['rolling_z_score']:.2f}</span></td>"
        f"<td>+{r['pct_above_rolling_mean']:.1f}%</td>"
        f"<td>{r['detection_method']}</td>"
        f"</tr>"
        for _, r in top_spikes.iterrows()
    )

    disp_json = json.dumps(fig_disp.to_plotly_json(), cls=PlotlyJSONEncoder)
    anom_json = json.dumps(fig_anom.to_plotly_json(), cls=PlotlyJSONEncoder)
    seas_json = json.dumps(fig_seas.to_plotly_json(), cls=PlotlyJSONEncoder)
    risk_json = json.dumps(fig_risk.to_plotly_json(), cls=PlotlyJSONEncoder)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AgriPrice — Regional Commodity Volatility & Anomaly Monitor</title>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <style>
    :root {{
      --bg: #F4F6F5;
      --card: #FFFFFF;
      --ink: #1F2933;
      --muted: #52606D;
      --accent: #1B4332;
      --accent-soft: #D8F3DC;
      --border: #E2E8F0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.5;
    }}
    header {{
      background: linear-gradient(135deg, #1B4332 0%, #2D6A4F 100%);
      color: #FFFFFF;
      padding: 28px 36px;
      border-bottom: 4px solid #40916C;
    }}
    header h1 {{ margin: 0 0 6px; font-size: 26px; font-weight: 700; }}
    header p {{ margin: 0; color: #D8F3DC; font-size: 14px; }}
    .container {{ max-width: 1360px; margin: 24px auto; padding: 0 24px 48px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 16px;
      margin-bottom: 24px;
    }}
    .kpi-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }}
    .kpi-label {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
    .kpi-val {{ font-size: 24px; font-weight: 700; color: var(--accent); margin-top: 6px; }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
    .chart-grid {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 20px;
    }}
    .panel {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }}
    .two-col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
    }}
    @media (max-width: 1024px) {{
      .two-col {{ grid-template-columns: 1fr; }}
    }}
    h2.section-title {{
      font-size: 17px;
      margin: 0 0 12px;
      color: var(--accent);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }}
    th, td {{
      padding: 9px 10px;
      text-align: left;
      border-bottom: 1px solid var(--border);
    }}
    th {{ background: #F8FAFC; color: var(--muted); font-weight: 600; }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
    }}
    .badge-red {{ background: #FEE2E2; color: #991B1B; }}
    footer {{
      text-align: center;
      color: var(--muted);
      font-size: 12px;
      margin-top: 28px;
    }}
  </style>
</head>
<body>
  <header>
    <h1>AgriPrice — Regional Commodity Volatility &amp; Anomaly Monitor</h1>
    <p>Interactive Procurement Comparator, Z-Score &amp; IQR Spike Monitor, and Quarterly Seasonality (Agmarknet Wholesale Standard: INR/Quintal)</p>
  </header>

  <div class="container">
    <section class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Clean Mandi Records</div>
        <div class="kpi-val">{etl_stats["clean_rows"]:,}</div>
        <div class="kpi-sub">From {etl_stats["raw_rows"]:,} raw records ({etl_stats["duplicates_removed"]:,} dupes removed)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Standardization Actions</div>
        <div class="kpi-val">{etl_stats["taxonomy_aliases_resolved"] + etl_stats["unit_mismatches_converted"]:,}</div>
        <div class="kpi-sub">{etl_stats["taxonomy_aliases_resolved"]:,} crop aliases &middot; {etl_stats["unit_mismatches_converted"]:,} unit fixes</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Flagged State Price Spikes</div>
        <div class="kpi-val">{analytics_stats["total_spikes_flagged"]:,}</div>
        <div class="kpi-sub">{analytics_stats["zscore_and_iqr_confirmed_spikes"]:,} confirmed by both Z-Score &amp; IQR</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Market Coverage</div>
        <div class="kpi-val">{etl_stats["distinct_states"]} States / {etl_stats["distinct_mandis"]} Mandis</div>
        <div class="kpi-sub">{etl_stats["distinct_commodities"]} staple commodities (Jan 2024 – Sep 2026)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Top Regional Spread</div>
        <div class="kpi-val">{analytics_stats["highest_regional_spread_pct"]}%</div>
        <div class="kpi-sub">{analytics_stats["highest_regional_spread_commodity"]} min-to-max state spread</div>
      </div>
    </section>

    <div class="chart-grid">
      <div class="panel">
        <div id="chart-dispersion"></div>
      </div>

      <div class="panel">
        <div id="chart-anomalies"></div>
      </div>

      <div class="two-col">
        <div class="panel">
          <div id="chart-seasonality"></div>
        </div>
        <div class="panel">
          <div id="chart-risk"></div>
        </div>
      </div>

      <div class="panel">
        <h2 class="section-title">Highest-Severity Flagged State Price Spikes</h2>
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>State</th>
              <th>Commodity</th>
              <th>Modal Price</th>
              <th>21D Mean</th>
              <th>Z-Score</th>
              <th>Jump %</th>
              <th>Detection Method</th>
            </tr>
          </thead>
          <tbody>
            {spike_rows_html}
          </tbody>
        </table>
      </div>
    </div>

    <footer>
      AgriPrice Analytics Pipeline &middot; SQLite + Pandas + Statsmodels + Plotly &middot; Standardized to INR/Quintal
    </footer>
  </div>

  <script>
    const dispFig = {disp_json};
    const anomFig = {anom_json};
    const seasFig = {seas_json};
    const riskFig = {risk_json};

    Plotly.newPlot("chart-dispersion", dispFig.data, dispFig.layout, {{responsive: true}});
    Plotly.newPlot("chart-anomalies", anomFig.data, anomFig.layout, {{responsive: true}});
    Plotly.newPlot("chart-seasonality", seasFig.data, seasFig.layout, {{responsive: true}});
    Plotly.newPlot("chart-risk", riskFig.data, riskFig.layout, {{responsive: true}});
  </script>
</body>
</html>
"""
    output_path.write_text(html, encoding="utf-8")
    return output_path

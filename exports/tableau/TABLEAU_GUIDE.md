# AgriPrice — Tableau Public Workbook Guide

Use these pre-cleaned, star-schema CSV extracts in **Tableau Public** (Desktop or Web Authoring) to publish the interactive Procurement Comparator & Anomaly Monitor.

## 1. Data Sources (`exports/tableau/`)
1. `fact_state_daily_prices.csv` — Primary daily state-level modal price & arrival panel (grains/staples standardized to `INR/Quintal`).
2. `fact_state_anomalies.csv` — Rolling Z-Score & IQR flagged state-level price spikes.
3. `mart_quarterly_seasonality.csv` — Decomposed Q1–Q4 seasonal indices and trend baselines by commodity.
4. `mart_procurement_comparator.csv` — Regional dispersion, volatility (`CV%`), best/peak quarters, and spread vs national average.

## 2. Recommended Data Model Relationships
Connect `fact_state_daily_prices` as the central table:
- Relate `fact_state_anomalies` on `state = state`, `commodity = commodity`, `arrival_date = arrival_date`.
- Relate `mart_procurement_comparator` on `state = state`, `commodity = commodity`.
- Relate `mart_quarterly_seasonality` on `commodity = commodity`, `quarter = quarter`.

## 3. Useful Calculated Fields
- **Regional Arbitrage Spread (INR/Qtl)**:
  `{FIXED [Commodity] : MAX([Avg Modal Qtl])} - {FIXED [Commodity] : MIN([Avg Modal Qtl])}`
- **Procurement Timing Signal**:
  `IF [Quarter] = [Best Procurement Quarter] THEN "Optimal Buy Window" ELSEIF [Quarter] = [Peak Risk Quarter] THEN "High Spike Risk" ELSE "Neutral" END`
- **Anomaly Flag**:
  `IF NOT ISNULL([Rolling Z Score]) THEN "Spiked (" + [Detection Method] + ")" ELSE "Normal" END`

## 4. Dashboard Layout (4 Worksheets)
1. **Regional Price Dispersion Map / Boxplot**: `State` vs `Median Modal Qtl` filtered by `Commodity`, sorted ascending by average landed price.
2. **State Anomaly Timeline**: Continuous `Arrival Date` on Columns, `Median Modal Qtl` on Rows, `Rolling Z Score` on Color/Size for spike markers.
3. **Quarterly Seasonality Heatmap**: `Commodity` on Rows, `Quarter (Q1–Q4)` on Columns, `Seasonal Index` on Color (diverging Red-White-Teal centered at `1.00`).
4. **Procurement Comparator Scorecard**: State-level comparison table showing `Avg Modal Qtl`, `Volatility Cv Pct`, `Spike Count`, `Best Procurement Quarter`, and `Spread Vs National Pct`.

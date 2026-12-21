# AgriPrice — Regional Commodity Volatility & Anomaly Monitor

End-to-end wholesale agricultural price analytics pipeline for Indian mandi markets (Agmarknet / `data.gov.in` schema), combining SQLite standardization, Pandas time-series cleaning, rolling Z-score and IQR anomaly detection, quarterly seasonality decomposition, and procurement comparison across Plotly, Tableau Public, and Excel.

## Architecture & Pipeline

```text
Raw Agmarknet CSV (64,875 rows)
        │
        ▼
[SQLite + SQL Standardization]  (sql/01_schema.sql, sql/02_clean_and_standardize.sql)
  ├─ Crop taxonomy alias resolution (12,089 records standardized)
  ├─ Unit normalization to INR/Quintal (7,458 Rs/Kg, Rs/20Kg, Rs/Ton conversions)
  └─ Min/Max bound swap repair (1,403 inversions fixed) & midpoint modal imputation
        │
        ▼
[Pandas Deduplication & Imputation]  (src/agriprice/etl.py)
  ├─ 871 duplicate mandi submissions removed -> 64,004 clean records
  ├─ 4,566 missing modal prices recovered (3,684 midpoint + 882 14-day rolling state median)
  └─ Aggregated into 48,607 daily state-commodity observations across 12 states & 36 mandis
        │
        ▼
[Volatility, Anomaly & Seasonality Engine]  (src/agriprice/analytics.py)
  ├─ Causal 21D rolling Z-score (>= 2.5) + 45D IQR upper-fence spike detection -> 1,500 spikes flagged
  ├─ Multiplicative quarterly seasonality decomposition (Q1–Q4) across 5 staple categories
  └─ State-by-commodity procurement comparator (83 pairs, CV%, spread vs national avg)
        │
        ▼
[Interactive Outputs & Procurement Packs]
  ├─ reports/agriprice_dashboard.html             (Self-contained Plotly dashboard)
  ├─ exports/AgriPrice_Procurement_Workbook.xlsx  (5-sheet Excel workbook with live margin formulas)
  └─ exports/tableau/                             (Star-schema CSV extracts + Tableau Public build guide)
```

## Key Findings (Jan 2024 – Sep 2026)

- **Data Standardization**: Processed **64,875** raw mandi records into **64,004** clean, deduplicated observations standardized to `INR/Quintal`, resolving **12,089** crop taxonomy aliases (`Pyaz` → `Onion`, `Bengal Gram(Gram)(Whole)` → `Bengal Gram (Chana)`, `Paddy(Dhan)(Common)` → `Paddy (Common)`, etc.) and **7,458** unit mismatches.
- **Spike Detection**: Flagged **1,500** abnormal state-level price spikes (**586** confirmed simultaneously by both 21-day rolling Z-score and 45-day IQR upper fence).
- **Quarterly Seasonality**: Decomposed Q1–Q4 seasonal indices across 12 commodities (`Bulbs & Tubers`, `Vegetables`, `Cereals`, `Pulses`, `Oilseeds & Spices`) — e.g. `Onion` drops to `0.78x` baseline in Q1–Q2 (₹1,917–₹1,920/Qtl) before surging to `1.23x` in Q3 (₹3,046/Qtl).
- **Regional Dispersion**: `Onion` exhibits a **23.94%** average state-to-state procurement spread between producing hubs (Madhya Pradesh / Maharashtra) and consuming coastal markets (Tamil Nadu / West Bengal).

## Project Structure

```text
├── config/
│   └── taxonomy_and_units.json          # Canonical crop taxonomy, state aliases, unit multipliers
├── data/                                # Generated locally when running the pipeline
│   ├── raw/agmarknet_mandi_raw.csv      # Raw Agmarknet wholesale records
│   ├── processed/mandi_prices_clean.csv # Standardized mandi dataset (INR/Quintal)
│   └── agriprice.db                     # SQLite analytical database
├── sql/
│   ├── 01_schema.sql                    # Relational & mart schema
│   ├── 02_clean_and_standardize.sql     # SQL taxonomy, unit, and bound repair pass
│   └── 03_analytical_marts.sql          # State daily aggregation and dispersion views
├── src/agriprice/
│   ├── generate_dataset.py              # Reproducible Agmarknet dataset generator
│   ├── etl.py                           # SQLite + Pandas cleaning & imputation pipeline
│   ├── analytics.py                     # Rolling Z-score/IQR spike detector & seasonality decomposition
│   ├── dashboard.py                     # Interactive Plotly HTML dashboard generator
│   ├── export_excel.py                  # Formatted multi-sheet Excel procurement workbook
│   ├── export_tableau.py                # Tableau Public CSV extract pack & build guide
│   └── pipeline.py                      # End-to-end CLI entrypoint
├── exports/
│   ├── AgriPrice_Procurement_Workbook.xlsx
│   └── tableau/
├── reports/
│   ├── agriprice_dashboard.html
│   └── pipeline_summary.json
└── tests/
    ├── test_etl.py
    ├── test_analytics.py
    └── test_exports.py
```

## Quickstart

```bash
# 1. Create virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .

# 2. Run the full ETL, anomaly detection, and export pipeline (generates raw CSV & SQLite DB)
python -m agriprice.pipeline --regenerate-raw

# 3. Run unit and integration tests
pytest -v
```

## Outputs

- **Interactive Plotly Dashboard**: Open `reports/agriprice_dashboard.html` in any browser to filter commodities, inspect state price dispersion with IQR bands, review flagged Z-score/IQR spikes, and compare Q1–Q4 seasonality heatmaps.
- **Excel Procurement & Margin Planner**: Open `exports/AgriPrice_Procurement_Workbook.xlsx` to model inter-state freight, gross spread, net margin %, and contract timing (`LOCK CONTRACT` / `OPPORTUNISTIC` / `HOLD / LOCAL`) using live formulas.
- **Tableau Public Pack**: Load the four star-schema CSVs from `exports/tableau/` into Tableau Public following `exports/tableau/TABLEAU_GUIDE.md`.

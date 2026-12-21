-- Core raw, cleaned, and mart tables for AgriPrice
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS vw_state_commodity_dispersion;
DROP TABLE IF EXISTS mart_procurement_comparator;
DROP TABLE IF EXISTS mart_quarterly_seasonality;
DROP TABLE IF EXISTS fact_state_anomalies;
DROP TABLE IF EXISTS fact_state_daily_prices;
DROP TABLE IF EXISTS fact_mandi_prices_clean;
DROP TABLE IF EXISTS etl_audit_log;
DROP TABLE IF EXISTS dim_unit_conversion;
DROP TABLE IF EXISTS dim_commodity_taxonomy;
DROP TABLE IF EXISTS raw_mandi_prices;

CREATE TABLE raw_mandi_prices (
    raw_id INTEGER PRIMARY KEY AUTOINCREMENT,
    state_raw TEXT,
    district_raw TEXT,
    market_raw TEXT,
    commodity_raw TEXT,
    variety_raw TEXT,
    grade_raw TEXT,
    arrival_date_raw TEXT,
    min_price_raw REAL,
    max_price_raw REAL,
    modal_price_raw REAL,
    unit_raw TEXT,
    arrivals_tonnes REAL,
    source_batch TEXT
);

CREATE TABLE dim_commodity_taxonomy (
    alias_lower TEXT PRIMARY KEY,
    canonical_commodity TEXT NOT NULL,
    produce_category TEXT NOT NULL
);

CREATE TABLE dim_unit_conversion (
    unit_lower TEXT PRIMARY KEY,
    multiplier_to_quintal REAL NOT NULL
);

CREATE TABLE fact_mandi_prices_clean (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_id INTEGER NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    market TEXT NOT NULL,
    commodity TEXT NOT NULL,
    produce_category TEXT NOT NULL,
    variety TEXT NOT NULL,
    grade TEXT NOT NULL,
    arrival_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    quarter TEXT NOT NULL,
    month INTEGER NOT NULL,
    min_price_qtl REAL,
    max_price_qtl REAL,
    modal_price_qtl REAL NOT NULL,
    arrivals_tonnes REAL,
    unit_standardized TEXT NOT NULL DEFAULT 'INR/Quintal',
    imputation_flag TEXT NOT NULL DEFAULT 'OBSERVED',
    price_fix_flag TEXT NOT NULL DEFAULT 'NONE',
    FOREIGN KEY (raw_id) REFERENCES raw_mandi_prices(raw_id)
);

CREATE INDEX idx_clean_state_comm_date
    ON fact_mandi_prices_clean (state, commodity, arrival_date);

CREATE INDEX idx_clean_comm_quarter
    ON fact_mandi_prices_clean (commodity, year, quarter);

CREATE TABLE fact_state_daily_prices (
    state TEXT NOT NULL,
    commodity TEXT NOT NULL,
    produce_category TEXT NOT NULL,
    arrival_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    quarter TEXT NOT NULL,
    month INTEGER NOT NULL,
    mandi_count INTEGER NOT NULL,
    mean_modal_qtl REAL NOT NULL,
    median_modal_qtl REAL NOT NULL,
    min_mandi_modal_qtl REAL NOT NULL,
    max_mandi_modal_qtl REAL NOT NULL,
    total_arrivals_tonnes REAL NOT NULL,
    PRIMARY KEY (state, commodity, arrival_date)
);

CREATE INDEX idx_state_daily_comm_date
    ON fact_state_daily_prices (commodity, arrival_date);

CREATE TABLE fact_state_anomalies (
    anomaly_id INTEGER PRIMARY KEY AUTOINCREMENT,
    state TEXT NOT NULL,
    commodity TEXT NOT NULL,
    produce_category TEXT NOT NULL,
    arrival_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    quarter TEXT NOT NULL,
    modal_price_qtl REAL NOT NULL,
    rolling_mean_qtl REAL NOT NULL,
    rolling_std_qtl REAL NOT NULL,
    rolling_z_score REAL NOT NULL,
    iqr_upper_fence_qtl REAL NOT NULL,
    iqr_lower_fence_qtl REAL NOT NULL,
    anomaly_direction TEXT NOT NULL,
    detection_method TEXT NOT NULL,
    pct_above_rolling_mean REAL NOT NULL
);

CREATE INDEX idx_anomalies_comm_state
    ON fact_state_anomalies (commodity, state, arrival_date);

CREATE TABLE mart_quarterly_seasonality (
    commodity TEXT NOT NULL,
    produce_category TEXT NOT NULL,
    quarter TEXT NOT NULL,
    avg_modal_qtl REAL NOT NULL,
    seasonal_index REAL NOT NULL,
    trend_mean_qtl REAL NOT NULL,
    quarterly_volatility_cv REAL NOT NULL,
    observation_days INTEGER NOT NULL,
    PRIMARY KEY (commodity, quarter)
);

CREATE TABLE mart_procurement_comparator (
    commodity TEXT NOT NULL,
    produce_category TEXT NOT NULL,
    state TEXT NOT NULL,
    avg_modal_qtl REAL NOT NULL,
    median_modal_qtl REAL NOT NULL,
    p25_modal_qtl REAL NOT NULL,
    p75_modal_qtl REAL NOT NULL,
    price_std_qtl REAL NOT NULL,
    volatility_cv_pct REAL NOT NULL,
    spike_count INTEGER NOT NULL,
    best_procurement_quarter TEXT NOT NULL,
    best_quarter_avg_qtl REAL NOT NULL,
    peak_risk_quarter TEXT NOT NULL,
    peak_quarter_avg_qtl REAL NOT NULL,
    national_avg_qtl REAL NOT NULL,
    spread_vs_national_pct REAL NOT NULL,
    total_arrivals_tonnes REAL NOT NULL,
    PRIMARY KEY (commodity, state)
);

CREATE TABLE etl_audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    step_name TEXT NOT NULL,
    records_affected INTEGER NOT NULL,
    notes TEXT,
    executed_at TEXT NOT NULL
);

-- Daily state-level panel and regional spread view
DELETE FROM fact_state_daily_prices;

INSERT INTO fact_state_daily_prices (
    state,
    commodity,
    produce_category,
    arrival_date,
    year,
    quarter,
    month,
    mandi_count,
    mean_modal_qtl,
    median_modal_qtl,
    min_mandi_modal_qtl,
    max_mandi_modal_qtl,
    total_arrivals_tonnes
)
SELECT
    state,
    commodity,
    produce_category,
    arrival_date,
    year,
    quarter,
    month,
    COUNT(DISTINCT market) AS mandi_count,
    ROUND(AVG(modal_price_qtl), 2) AS mean_modal_qtl,
    ROUND(AVG(modal_price_qtl), 2) AS median_modal_qtl,
    ROUND(MIN(modal_price_qtl), 2) AS min_mandi_modal_qtl,
    ROUND(MAX(modal_price_qtl), 2) AS max_mandi_modal_qtl,
    ROUND(SUM(arrivals_tonnes), 2) AS total_arrivals_tonnes
FROM fact_mandi_prices_clean
WHERE modal_price_qtl > 0
GROUP BY state, commodity, produce_category, arrival_date, year, quarter, month;

CREATE VIEW IF NOT EXISTS vw_state_commodity_dispersion AS
SELECT
    commodity,
    produce_category,
    COUNT(DISTINCT state) AS reporting_states,
    ROUND(MIN(avg_modal_qtl), 2) AS lowest_state_avg_qtl,
    ROUND(MAX(avg_modal_qtl), 2) AS highest_state_avg_qtl,
    ROUND(MAX(avg_modal_qtl) - MIN(avg_modal_qtl), 2) AS regional_spread_qtl,
    ROUND(
        (MAX(avg_modal_qtl) - MIN(avg_modal_qtl)) * 100.0 / NULLIF(MIN(avg_modal_qtl), 0),
        2
    ) AS arbitrage_spread_pct
FROM mart_procurement_comparator
GROUP BY commodity, produce_category;

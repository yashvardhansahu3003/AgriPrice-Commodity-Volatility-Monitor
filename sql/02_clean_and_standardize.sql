-- Normalize state/crop aliases, convert units to INR/Quintal, and fix inverted min/max bounds
DELETE FROM fact_mandi_prices_clean;

INSERT INTO fact_mandi_prices_clean (
    raw_id,
    state,
    district,
    market,
    commodity,
    produce_category,
    variety,
    grade,
    arrival_date,
    year,
    quarter,
    month,
    min_price_qtl,
    max_price_qtl,
    modal_price_qtl,
    arrivals_tonnes,
    unit_standardized,
    imputation_flag,
    price_fix_flag
)
WITH normalized AS (
    SELECT
        r.raw_id,
        CASE LOWER(TRIM(r.state_raw))
            WHEN 'mh' THEN 'Maharashtra'
            WHEN 'maharashtra' THEN 'Maharashtra'
            WHEN 'mp' THEN 'Madhya Pradesh'
            WHEN 'madhya pradesh' THEN 'Madhya Pradesh'
            WHEN 'up' THEN 'Uttar Pradesh'
            WHEN 'uttar pradesh' THEN 'Uttar Pradesh'
            WHEN 'ka' THEN 'Karnataka'
            WHEN 'karnataka' THEN 'Karnataka'
            WHEN 'gj' THEN 'Gujarat'
            WHEN 'gujarat' THEN 'Gujarat'
            WHEN 'rj' THEN 'Rajasthan'
            WHEN 'rajasthan' THEN 'Rajasthan'
            WHEN 'pb' THEN 'Punjab'
            WHEN 'punjab' THEN 'Punjab'
            WHEN 'ap' THEN 'Andhra Pradesh'
            WHEN 'andhra pradesh' THEN 'Andhra Pradesh'
            WHEN 'wb' THEN 'West Bengal'
            WHEN 'west bengal' THEN 'West Bengal'
            WHEN 'tn' THEN 'Tamil Nadu'
            WHEN 'tamil nadu' THEN 'Tamil Nadu'
            WHEN 'br' THEN 'Bihar'
            WHEN 'bihar' THEN 'Bihar'
            WHEN 'ts' THEN 'Telangana'
            WHEN 'telangana' THEN 'Telangana'
            ELSE TRIM(r.state_raw)
        END AS state_clean,
        TRIM(r.district_raw) AS district_clean,
        TRIM(r.market_raw) AS market_clean,
        COALESCE(t.canonical_commodity, TRIM(r.commodity_raw)) AS commodity_clean,
        COALESCE(t.produce_category, 'Other') AS produce_category,
        COALESCE(NULLIF(TRIM(r.variety_raw), ''), 'Other') AS variety_clean,
        COALESCE(NULLIF(TRIM(r.grade_raw), ''), 'FAQ') AS grade_clean,
        TRIM(r.arrival_date_raw) AS arrival_date,
        CAST(SUBSTR(TRIM(r.arrival_date_raw), 1, 4) AS INTEGER) AS yr,
        CAST(SUBSTR(TRIM(r.arrival_date_raw), 6, 2) AS INTEGER) AS mo,
        CASE
            WHEN r.min_price_raw IS NOT NULL AND r.min_price_raw > 0
                THEN r.min_price_raw * COALESCE(u.multiplier_to_quintal, 1.0)
            ELSE NULL
        END AS min_qtl_raw,
        CASE
            WHEN r.max_price_raw IS NOT NULL AND r.max_price_raw > 0
                THEN r.max_price_raw * COALESCE(u.multiplier_to_quintal, 1.0)
            ELSE NULL
        END AS max_qtl_raw,
        CASE
            WHEN r.modal_price_raw IS NOT NULL AND r.modal_price_raw > 0
                THEN r.modal_price_raw * COALESCE(u.multiplier_to_quintal, 1.0)
            ELSE NULL
        END AS modal_qtl_raw,
        CASE
            WHEN r.arrivals_tonnes IS NOT NULL AND r.arrivals_tonnes >= 0 THEN r.arrivals_tonnes
            ELSE 0.0
        END AS arrivals_clean
    FROM raw_mandi_prices r
    LEFT JOIN dim_commodity_taxonomy t
        ON LOWER(TRIM(r.commodity_raw)) = t.alias_lower
    LEFT JOIN dim_unit_conversion u
        ON LOWER(REPLACE(TRIM(COALESCE(r.unit_raw, 'rs./quintal')), ' ', '')) = u.unit_lower
    WHERE TRIM(COALESCE(r.arrival_date_raw, '')) GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
      AND TRIM(COALESCE(r.market_raw, '')) <> ''
      AND TRIM(COALESCE(r.state_raw, '')) <> ''
),
bounds_repaired AS (
    SELECT
        *,
        CASE
            WHEN min_qtl_raw IS NOT NULL AND max_qtl_raw IS NOT NULL AND min_qtl_raw > max_qtl_raw
                THEN max_qtl_raw
            ELSE min_qtl_raw
        END AS min_qtl,
        CASE
            WHEN min_qtl_raw IS NOT NULL AND max_qtl_raw IS NOT NULL AND min_qtl_raw > max_qtl_raw
                THEN min_qtl_raw
            ELSE max_qtl_raw
        END AS max_qtl,
        CASE
            WHEN min_qtl_raw IS NOT NULL AND max_qtl_raw IS NOT NULL AND min_qtl_raw > max_qtl_raw
                THEN 'SWAPPED_MIN_MAX'
            ELSE 'NONE'
        END AS price_fix_flag
    FROM normalized
)
SELECT
    raw_id,
    state_clean,
    district_clean,
    market_clean,
    commodity_clean,
    produce_category,
    variety_clean,
    grade_clean,
    arrival_date,
    yr,
    'Q' || CAST(((mo - 1) / 3) + 1 AS TEXT) AS quarter,
    mo,
    ROUND(min_qtl, 2),
    ROUND(max_qtl, 2),
    ROUND(
        CASE
            WHEN modal_qtl_raw IS NOT NULL THEN modal_qtl_raw
            WHEN min_qtl IS NOT NULL AND max_qtl IS NOT NULL THEN (min_qtl + max_qtl) / 2.0
            WHEN min_qtl IS NOT NULL THEN min_qtl
            WHEN max_qtl IS NOT NULL THEN max_qtl
            ELSE -1.0
        END,
        2
    ) AS modal_price_qtl,
    ROUND(arrivals_clean, 2),
    'INR/Quintal',
    CASE
        WHEN modal_qtl_raw IS NOT NULL THEN 'OBSERVED'
        WHEN min_qtl IS NOT NULL AND max_qtl IS NOT NULL THEN 'IMPUTED_MIDPOINT'
        WHEN min_qtl IS NOT NULL OR max_qtl IS NOT NULL THEN 'IMPUTED_BOUND'
        ELSE 'NEEDS_SERIES_IMPUTATION'
    END AS imputation_flag,
    price_fix_flag
FROM bounds_repaired;

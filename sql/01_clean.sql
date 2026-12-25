-- =============================================================================
-- Zippto Night Owl: Data Cleaning Pipeline (DuckDB SQL)
-- Produces cleaned tables for M1 (Data Quality) and M3 (12 Business Questions)
-- =============================================================================

-- 1. Load raw CSVs
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv_auto('data/raw/orders.csv', types={'order_id': 'VARCHAR', 'customer_id': 'VARCHAR', 'store_id': 'VARCHAR', 'rider_id': 'VARCHAR', 'city': 'VARCHAR', 'created_at': 'VARCHAR', 'source_system': 'VARCHAR', 'status': 'VARCHAR', 'promo_code': 'VARCHAR'});

CREATE OR REPLACE TABLE stores AS
SELECT * FROM read_csv_auto('data/raw/stores.csv');

CREATE OR REPLACE TABLE customers AS
SELECT * FROM read_csv_auto('data/raw/customers.csv');

CREATE OR REPLACE TABLE experiment_assignment AS
SELECT * FROM read_csv_auto('data/raw/experiment_assignment.csv');

CREATE OR REPLACE TABLE cost_rider_by_hour AS
SELECT * FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

-- 2. Normalize city spellings and convert UTC (legacy_pos, 'Z') timestamps to IST (+5h 30m)
CREATE OR REPLACE TABLE normalized_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
        ELSE NULL
    END AS city_clean,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN CAST(strptime(REPLACE(created_at, 'Z', ''), '%Y-%m-%dT%H:%M:%S') AS TIMESTAMP) + INTERVAL '330 minutes'
        ELSE CAST(strptime(created_at, '%Y-%m-%d %H:%M:%S') AS TIMESTAMP)
    END AS created_at_ist,
    created_at AS created_at_raw,
    source_system,
    (source_system = 'legacy_pos') AS was_utc,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM raw_orders;

-- 3. Deduplicate on order_id AFTER normalization (prefer 'app' over 'legacy_pos')
CREATE OR REPLACE TABLE deduped_orders AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_ist
        ) AS rn
    FROM normalized_orders
)
WHERE rn = 1;

-- 4. Remove test orders
CREATE OR REPLACE TABLE clean_all_statuses AS
SELECT * FROM deduped_orders
WHERE is_test = FALSE;

-- 5. Aggregate REFUNDED negative rows linked via base_order_id (strip '-R' suffix)
CREATE OR REPLACE TABLE refunds_agg AS
SELECT
    REGEXP_REPLACE(order_id, '-R$', '') AS base_order_id,
    SUM(gmv) AS refund_gmv,
    COUNT(*) AS refund_count
FROM clean_all_statuses
WHERE status = 'REFUNDED'
GROUP BY 1;

-- 6. Final cleaned DELIVERED orders table enriched with dimensions & unit economics inputs
CREATE OR REPLACE TABLE orders_clean AS
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city_clean AS city,
    d.created_at_ist,
    DATE_TRUNC('day', d.created_at_ist) AS order_date,
    EXTRACT(hour FROM d.created_at_ist) AS hour_ist,
    (EXTRACT(hour FROM d.created_at_ist) BETWEEN 0 AND 3) AS is_night,
    (d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (DATE_DIFF('day', TIMESTAMP '2026-08-03 00:00:00', d.created_at_ist) // 7) + 1 AS week_num,
    d.gmv,
    d.discount,
    d.delivery_fee,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    COALESCE(r.refund_count, 0) AS refund_count,
    (d.gmv + COALESCE(r.refund_gmv, 0.0)) AS net_gmv,
    0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
    cr.rider_cost_per_order,
    7.0 AS packaging_cost,
    (0.22 * (d.gmv - d.discount) + d.delivery_fee) - cr.rider_cost_per_order - 7.0 AS cm_before_store,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    (d.delivered_minutes <= d.promised_minutes) AS is_on_time,
    s.night_enabled,
    e.experiment_group
FROM clean_all_statuses d
LEFT JOIN refunds_agg r
    ON d.order_id = r.base_order_id
LEFT JOIN cost_rider_by_hour cr
    ON EXTRACT(hour FROM d.created_at_ist) = cr.hour
LEFT JOIN stores s
    ON d.store_id = s.store_id
LEFT JOIN experiment_assignment e
    ON d.customer_id = e.customer_id
WHERE d.status = 'DELIVERED';

-- 7. Complete store-night spine for night-enabled stores since launch (incl. zero-order nights)
CREATE OR REPLACE TABLE store_nights AS
WITH dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT store_id, city FROM stores WHERE night_enabled = TRUE
),
night_orders AS (
    SELECT
        store_id,
        CAST(order_date AS DATE) AS night_date,
        COUNT(*) AS night_orders,
        SUM(cm_before_store) AS night_cm_before_store
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY 1, 2
)
SELECT
    ns.store_id,
    ns.city,
    d.night_date,
    COALESCE(no.night_orders, 0) AS night_orders,
    COALESCE(no.night_cm_before_store, 0.0) AS night_cm_before_store,
    2300.0 AS store_night_cost
FROM night_stores ns
CROSS JOIN dates d
LEFT JOIN night_orders no
    ON ns.store_id = no.store_id AND d.night_date = no.night_date;

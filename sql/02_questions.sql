-- =============================================================================
-- Zippto Night Owl: The 12 Business Questions (DuckDB SQL)
-- Assumes tables created by sql/01_clean.sql
-- =============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_all_16w
FROM orders_clean;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM orders_clean
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM orders_clean
WHERE since_launch;

-- Q4: What is the average order value (GMV) of night and day orders since launch?
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv
FROM orders_clean
WHERE since_launch
GROUP BY 1
ORDER BY 1 DESC;

-- Q5: What is the on-time % (delivered within promised minutes) for night and day since launch?
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM orders_clean
WHERE since_launch
GROUP BY 1
ORDER BY 1 DESC;

-- Q6: What is the contribution margin per order for night and day since launch
--     (including night store cost for store-nights with zero orders)?
WITH night_cost AS (
    SELECT SUM(store_night_cost) AS total_store_cost FROM store_nights
)
SELECT
    CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(
        (SUM(o.cm_before_store) - CASE WHEN o.is_night THEN MAX(nc.total_store_cost) ELSE 0.0 END) / COUNT(*),
        2
    ) AS cm_per_order_inr
FROM orders_clean o
CROSS JOIN night_cost nc
WHERE o.since_launch
GROUP BY o.is_night
ORDER BY o.is_night DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_store_cost AS (
    SELECT city, SUM(store_night_cost) AS total_store_cost, COUNT(*) AS store_nights
    FROM store_nights
    GROUP BY city
)
SELECT
    o.city,
    COUNT(*) AS night_orders,
    ROUND(COUNT(*) * 1.0 / MAX(c.store_nights), 2) AS orders_per_store_night,
    ROUND((SUM(o.cm_before_store) - MAX(c.total_store_cost)) / COUNT(*), 2) AS cm_per_night_order_inr
FROM orders_clean o
JOIN city_store_cost c ON o.city = c.city
WHERE o.since_launch AND o.is_night
GROUP BY o.city
ORDER BY cm_per_night_order_inr ASC;

-- Q8: Night repeat rate (% of customers with >=1 night order who placed >=2 since launch)
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
    ROUND(SUM(ABS(refund_gmv)), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(100.0 * SUM(ABS(refund_gmv)) / SUM(gmv), 2) AS refund_rate_pct
FROM orders_clean
WHERE since_launch
GROUP BY 1
ORDER BY 1 DESC;

-- Q10: How many duplicate order rows did you remove? (after city & UTC->IST normalization)
SELECT
    (SELECT COUNT(*) FROM normalized_orders) - (SELECT COUNT(*) FROM deduped_orders) AS duplicates_removed;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z' OR source_system = 'legacy_pos';

-- Q12: Experiment — night orders per assigned user (free_delivery vs control) & % lift
WITH user_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
),
by_group AS (
    SELECT
        e.experiment_group,
        COUNT(*) AS assigned_users,
        SUM(COALESCE(u.night_orders, 0)) AS total_night_orders,
        AVG(COALESCE(u.night_orders, 0)) AS night_orders_per_user
    FROM experiment_assignment e
    LEFT JOIN user_night u ON e.customer_id = u.customer_id
    GROUP BY e.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
        ) / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (),
        2
    ) AS pct_lift_fd_vs_ctrl
FROM by_group
ORDER BY experiment_group DESC;

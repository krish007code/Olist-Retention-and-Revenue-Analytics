-- =============================================================
-- 05_anomalies.sql
-- Purpose : Anomaly flagging — all thresholds defined here
-- Covers  : Daily revenue Z-score flags, order-level payment
--           outliers, delivery time outliers
-- Note    : SQLite has no native STDDEV function.
--           Population std dev is computed as:
--           SQRT(AVG(x * x) - AVG(x) * AVG(x))
-- Threshold: |Z| > 2.0 flags a value as anomalous
-- Filters : Only 'delivered' orders; payment_value > 0
-- Uses    : CTEs, window AVG(), SQRT(), ABS(), JULIANDAY()
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: DAILY REVENUE ANOMALIES
-- Metric  : daily_revenue = SUM(payment_value) per calendar day
--           for delivered orders.
-- Z-score : (daily_revenue - global_mean) / global_stddev
-- Flag    : ABS(z_score) > 2.0
-- Each flagged day gets a likely_cause label to investigate.
-- -------------------------------------------------------------

-- [anom_daily_revenue] Daily revenue with Z-score and anomaly flag
WITH daily_revenue AS (
    SELECT
        DATE(o.order_purchase_timestamp) AS order_day,
        ROUND(SUM(op.payment_value), 2) AS daily_revenue,
        COUNT(DISTINCT o.order_id) AS order_cnt
    FROM orders AS o
    INNER JOIN order_payments AS op
        ON o.order_id = op.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY DATE(o.order_purchase_timestamp)
),

global_stats AS (
    SELECT
        AVG(daily_revenue) AS mean_rev,
        SQRT(
            AVG(daily_revenue * daily_revenue)
            - AVG(daily_revenue) * AVG(daily_revenue)
        ) AS stddev_rev
    FROM daily_revenue
),

scored AS (
    SELECT
        dr.order_day,
        dr.daily_revenue,
        dr.order_cnt,
        gs.mean_rev,
        gs.stddev_rev,
        ROUND(
            (dr.daily_revenue - gs.mean_rev) / gs.stddev_rev,
            2
        ) AS z_score
    FROM daily_revenue AS dr
    CROSS JOIN global_stats AS gs
)

SELECT
    order_day,
    daily_revenue,
    order_cnt,
    z_score,
    ROUND(mean_rev, 2) AS mean_daily_rev,
    ROUND(stddev_rev, 2) AS stddev_daily_rev,
    CASE WHEN ABS(z_score) > 2.0 THEN 1 ELSE 0 END AS is_anomaly,
    CASE
        WHEN
            z_score > 2.0
            AND STRFTIME('%m', order_day) = '11'
            THEN 'High — likely Black Friday / seasonal promotion'
        WHEN
            z_score > 2.0
            AND STRFTIME('%m', order_day) = '12'
            THEN 'High — likely Christmas / year-end shopping'
        WHEN z_score > 2.0
            THEN 'High — unexplained spike; check for campaign or data entry'
        WHEN
            z_score < -2.0
            AND STRFTIME('%u', order_day) IN ('6', '7')
            THEN 'Low — weekend; lower baseline expected'
        WHEN z_score < -2.0
            THEN 'Low — unexplained drop; check for outage or holiday'
        ELSE 'Normal'
    END AS likely_cause
FROM scored
ORDER BY order_day;


-- -------------------------------------------------------------
-- SECTION 2: ORDER-LEVEL PAYMENT OUTLIERS
-- Metric  : order_total = SUM(payment_value) per order
-- Outlier : order_total > mean + 3 * stddev (upper tail only;
--           very high-value orders are the business risk)
-- Joins category to give context on what was purchased.
-- -------------------------------------------------------------

-- [anom_payment_outliers] High-value order outliers
WITH order_totals AS (
    SELECT
        op.order_id,
        ROUND(SUM(op.payment_value), 2) AS order_total
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY op.order_id
),

global_stats AS (
    SELECT
        AVG(order_total) AS mean_val,
        SQRT(
            AVG(order_total * order_total)
            - AVG(order_total) * AVG(order_total)
        ) AS stddev_val
    FROM order_totals
),

flagged_orders AS (
    SELECT
        ot.order_id,
        ot.order_total,
        ROUND(gs.mean_val, 2) AS mean_order_val,
        ROUND(gs.stddev_val, 2) AS stddev_order_val,
        ROUND(
            (ot.order_total - gs.mean_val) / gs.stddev_val,
            2
        ) AS z_score
    FROM order_totals AS ot
    CROSS JOIN global_stats AS gs
    WHERE ot.order_total > gs.mean_val + 3.0 * gs.stddev_val
)

SELECT
    fo.order_id,
    fo.order_total,
    fo.mean_order_val,
    fo.stddev_order_val,
    fo.z_score,
    o.order_purchase_timestamp,
    COALESCE(
        ct.product_category_name_english, 'uncategorised'
    ) AS top_category,
    CASE
        WHEN fo.order_total > fo.mean_order_val + 5.0 * fo.stddev_order_val
            THEN 'Extreme outlier — verify for fraud or data error'
        ELSE 'High-value order — verify instalment plan is complete'
    END AS likely_cause
FROM flagged_orders AS fo
INNER JOIN orders AS o
    ON fo.order_id = o.order_id
LEFT JOIN order_items AS oi
    ON fo.order_id = oi.order_id
LEFT JOIN products AS p
    ON oi.product_id = p.product_id
LEFT JOIN category_translation AS ct
    ON p.product_category_name = ct.product_category_name
GROUP BY
    fo.order_id,
    fo.order_total,
    fo.mean_order_val,
    fo.stddev_order_val,
    fo.z_score,
    o.order_purchase_timestamp,
    top_category,
    likely_cause
ORDER BY fo.order_total DESC;


-- -------------------------------------------------------------
-- SECTION 3: DELIVERY TIME OUTLIERS
-- Metric  : delivery_days = days from purchase to delivery
--           for delivered orders with both timestamps present
-- Outlier : delivery_days > mean + 3 * stddev
-- Excludes the 8 delivered orders with null delivery date
-- (identified in audit 01).
-- -------------------------------------------------------------

-- [anom_delivery_outliers] Unusually long delivery times
WITH delivery_times AS (
    SELECT
        order_id,
        order_purchase_timestamp,
        order_delivered_customer_date,
        CAST(
            JULIANDAY(order_delivered_customer_date)
            - JULIANDAY(order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days
    FROM orders
    WHERE
        order_status = 'delivered'
        AND order_delivered_customer_date IS NOT NULL
        AND order_purchase_timestamp IS NOT NULL
),

global_stats AS (
    SELECT
        AVG(delivery_days) AS mean_days,
        SQRT(
            AVG(delivery_days * delivery_days)
            - AVG(delivery_days) * AVG(delivery_days)
        ) AS stddev_days
    FROM delivery_times
)

SELECT
    dt.order_id,
    dt.order_purchase_timestamp,
    dt.order_delivered_customer_date,
    dt.delivery_days,
    ROUND(gs.mean_days, 1) AS mean_delivery_days,
    ROUND(gs.stddev_days, 1) AS stddev_delivery_days,
    ROUND(
        (dt.delivery_days - gs.mean_days) / gs.stddev_days,
        2
    ) AS z_score,
    CASE
        WHEN dt.delivery_days > gs.mean_days + 5.0 * gs.stddev_days
            THEN 'Extreme delay — possible lost shipment or data error'
        ELSE 'Long delivery — check seller region or carrier issue'
    END AS likely_cause
FROM delivery_times AS dt
CROSS JOIN global_stats AS gs
WHERE dt.delivery_days > gs.mean_days + 3.0 * gs.stddev_days
ORDER BY dt.delivery_days DESC;


-- -------------------------------------------------------------
-- SECTION 4: ANOMALY SUMMARY
-- Counts flagged rows from each anomaly type in one place.
-- Used to populate the interpretation table in the README.
-- -------------------------------------------------------------

-- [anom_summary] Count of anomalies per type
WITH daily_revenue AS (
    SELECT
        DATE(o.order_purchase_timestamp) AS order_day,
        ROUND(SUM(op.payment_value), 2) AS daily_revenue
    FROM orders AS o
    INNER JOIN order_payments AS op
        ON o.order_id = op.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY DATE(o.order_purchase_timestamp)
),

daily_stats AS (
    SELECT
        AVG(daily_revenue) AS mean_rev,
        SQRT(
            AVG(daily_revenue * daily_revenue)
            - AVG(daily_revenue) * AVG(daily_revenue)
        ) AS stddev_rev
    FROM daily_revenue
),

order_totals AS (
    SELECT
        op.order_id,
        ROUND(SUM(op.payment_value), 2) AS order_total
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY op.order_id
),

order_stats AS (
    SELECT
        AVG(order_total) AS mean_val,
        SQRT(
            AVG(order_total * order_total)
            - AVG(order_total) * AVG(order_total)
        ) AS stddev_val
    FROM order_totals
),

delivery_times AS (
    SELECT
        CAST(
            JULIANDAY(order_delivered_customer_date)
            - JULIANDAY(order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days
    FROM orders
    WHERE
        order_status = 'delivered'
        AND order_delivered_customer_date IS NOT NULL
        AND order_purchase_timestamp IS NOT NULL
),

delivery_stats AS (
    SELECT
        AVG(delivery_days) AS mean_days,
        SQRT(
            AVG(delivery_days * delivery_days)
            - AVG(delivery_days) * AVG(delivery_days)
        ) AS stddev_days
    FROM delivery_times
)

SELECT
    'daily_revenue_z>2' AS anomaly_type,
    SUM(
        CASE
            WHEN
                ABS(
                    (dr.daily_revenue - ds.mean_rev) / ds.stddev_rev
                ) > 2.0
                THEN 1
            ELSE 0
        END
    ) AS flagged_cnt
FROM daily_revenue AS dr
CROSS JOIN daily_stats AS ds
UNION ALL
SELECT
    'order_payment_z>3' AS anomaly_type,
    COUNT(*) AS flagged_cnt
FROM order_totals AS ot
CROSS JOIN order_stats AS os
WHERE ot.order_total > os.mean_val + 3.0 * os.stddev_val
UNION ALL
SELECT
    'delivery_days_z>3' AS anomaly_type,
    COUNT(*) AS flagged_cnt
FROM delivery_times AS dt
CROSS JOIN delivery_stats AS ds
WHERE dt.delivery_days > ds.mean_days + 3.0 * ds.stddev_days;

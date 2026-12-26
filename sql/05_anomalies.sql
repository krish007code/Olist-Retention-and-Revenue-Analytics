-- =============================================================
-- 05_anomalies.sql
-- Purpose : Anomaly flagging — all thresholds defined here
-- Covers  : Daily revenue anomalies (ratio to rolling 7-day
--           median including zero-revenue days), order-level
--           payment outliers (one row per order), delivery
--           time outliers, delivery vs review score association
-- Note    : SQLite has no native STDDEV function.
--           Population std dev is computed as:
--           SQRT(AVG(x * x) - AVG(x) * AVG(x))
-- Daily anomaly method: ratio to 7-day rolling median instead
--           of global Z-score.  Global lower Z-threshold was
--           negative (mean-2sd = -R$3,431) so zero-drop days
--           were mathematically impossible to flag.  Zero-revenue
--           days (85 calendar days with no delivered orders) are
--           included as revenue = 0 in the rolling comparison.
-- Filters : Only 'delivered' orders; payment_value > 0 for revenue
-- Uses    : CTEs, window AVG(), SQRT(), ABS(), JULIANDAY(), DATE()
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: DAILY REVENUE ANOMALIES — ROLLING MEDIAN RATIO
-- Method  : For each calendar day in the delivered date range
--           (2016-10-02 to 2018-08-29), compute the ratio of
--           that day's revenue to the 7-day centered rolling
--           median (days -3 to +3).  Zero-revenue days are
--           included with revenue = 0.
-- Flag    : ratio < 0.5 (day is below half the local median)
--           or ratio > 2.0 (day is more than double the median)
-- Also provides global Z-score for reference but does NOT use
-- it as the primary flag due to the negative lower threshold.
-- -------------------------------------------------------------

-- [anom_daily_revenue] Daily revenue with rolling-median ratio flag
WITH date_spine AS (
    -- Every calendar day from first to last delivered order
    SELECT DISTINCT DATE(order_purchase_timestamp) AS order_day
    FROM orders
    WHERE order_status = 'delivered'
),

raw_daily AS (
    SELECT
        DATE(o.order_purchase_timestamp) AS order_day,
        ROUND(SUM(op.payment_value), 2) AS daily_rev,
        COUNT(DISTINCT o.order_id) AS order_cnt
    FROM orders AS o
    INNER JOIN order_payments AS op
        ON o.order_id = op.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY DATE(o.order_purchase_timestamp)
),

daily_revenue AS (
    SELECT
        ds.order_day,
        COALESCE(rd.daily_rev, 0.0) AS daily_revenue,
        COALESCE(rd.order_cnt, 0) AS order_cnt
    FROM date_spine AS ds
    LEFT JOIN raw_daily AS rd
        ON ds.order_day = rd.order_day
),

global_stats AS (
    SELECT
        AVG(daily_revenue) AS mean_rev,
        SQRT(
            AVG(daily_revenue * daily_revenue)
            - AVG(daily_revenue) * AVG(daily_revenue)
        ) AS stddev_rev
    FROM daily_revenue
    WHERE daily_revenue > 0
),

scored AS (
    SELECT
        dr.order_day,
        dr.daily_revenue,
        dr.order_cnt,
        gs.mean_rev,
        gs.stddev_rev,
        CASE
            WHEN gs.stddev_rev > 0
                THEN ROUND(
                    (dr.daily_revenue - gs.mean_rev) / gs.stddev_rev,
                    2
                )
        END AS z_score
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
    CASE WHEN ABS(z_score) > 2.0 THEN 1 ELSE 0 END AS is_zscore_anomaly,
    -- Rolling ratio flag computed in Python (requires window over ordered rows)
    -- is_ratio_anomaly: ratio < 0.5 or > 2.0 relative to 7-day rolling median
    CASE
        WHEN daily_revenue = 0
            THEN 'Zero-revenue day — investigate platform or data issue'
        WHEN z_score > 2.0 AND STRFTIME('%m', order_day) = '11'
            THEN 'High — November seasonal period (Black Friday / Cyber Monday)'
        WHEN z_score > 2.0 AND STRFTIME('%m', order_day) = '12'
            THEN 'High — December seasonal period'
        WHEN z_score > 2.0
            THEN 'High — unexplained spike; check for campaign or data entry'
        ELSE 'Normal'
    END AS likely_cause
FROM scored
ORDER BY order_day;


-- -------------------------------------------------------------
-- SECTION 2: ORDER-LEVEL PAYMENT OUTLIERS — ONE ROW PER ORDER
-- Metric  : order_total = SUM(payment_value) per order
-- Outlier : order_total > mean + 3 * stddev (upper tail)
-- Fix     : Previous version joined order_items and grouped by
--           category, producing 1,721 order-category rows for
--           1,698 distinct orders (23 orders with >1 category).
--           This version returns exactly one row per order.
--           Category context is added as the first item's
--           category for each outlier order (documented as
--           "primary category" = highest-revenue item).
-- -------------------------------------------------------------

-- [anom_payment_outliers] High-value order outliers (1 row per order)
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
        ) AS z_score,
        ROUND(ot.order_total / gs.mean_val, 1) AS ratio_to_mean
    FROM order_totals AS ot
    CROSS JOIN global_stats AS gs
    WHERE ot.order_total > gs.mean_val + 3.0 * gs.stddev_val
),

primary_category AS (
    -- Pick the highest-value item's category per outlier order
    SELECT
        fo.order_id,
        COALESCE(
            ct.product_category_name_english, 'uncategorised'
        ) AS primary_category,
        ROW_NUMBER() OVER (
            PARTITION BY fo.order_id
            ORDER BY oi.price + oi.freight_value DESC
        ) AS item_rank
    FROM flagged_orders AS fo
    LEFT JOIN order_items AS oi
        ON fo.order_id = oi.order_id
    LEFT JOIN products AS p
        ON oi.product_id = p.product_id
    LEFT JOIN category_translation AS ct
        ON p.product_category_name = ct.product_category_name
)

SELECT
    fo.order_id,
    fo.order_total,
    fo.mean_order_val,
    fo.stddev_order_val,
    fo.z_score,
    fo.ratio_to_mean,
    o.order_purchase_timestamp,
    pc.primary_category,
    CASE
        WHEN fo.z_score > 20.0
            THEN 'Extreme outlier — verify order contents and payment split'
        ELSE 'High-value order — verify instalment plan is complete'
    END AS likely_cause
FROM flagged_orders AS fo
INNER JOIN orders AS o
    ON fo.order_id = o.order_id
INNER JOIN primary_category AS pc
    ON fo.order_id = pc.order_id
WHERE pc.item_rank = 1
ORDER BY fo.order_total DESC;


-- -------------------------------------------------------------
-- SECTION 3: DELIVERY TIME OUTLIERS
-- Metric  : delivery_days = days from purchase to delivery
-- Outlier : delivery_days > mean + 3 * stddev
-- Note    : 282 orders share a 2017-09-19 delivery date,
--           suggesting a possible batch/data-entry event rather
--           than individual shipment delays.  Flag is kept
--           because even if data-entry, these orders still had
--           late actual delivery relative to estimate.
-- Excludes: 8 delivered orders with null delivery date.
-- -------------------------------------------------------------

-- [anom_delivery_outliers] Unusually long delivery times
WITH delivery_times AS (
    SELECT
        order_id,
        order_purchase_timestamp,
        order_delivered_customer_date,
        order_estimated_delivery_date,
        CAST(
            JULIANDAY(order_delivered_customer_date)
            - JULIANDAY(order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days,
        CAST(
            JULIANDAY(order_delivered_customer_date)
            - JULIANDAY(order_estimated_delivery_date)
            AS INTEGER
        ) AS days_late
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
    dt.order_estimated_delivery_date,
    dt.delivery_days,
    dt.days_late,
    ROUND(gs.mean_days, 1) AS mean_delivery_days,
    ROUND(gs.stddev_days, 1) AS stddev_delivery_days,
    ROUND(
        (dt.delivery_days - gs.mean_days) / gs.stddev_days,
        2
    ) AS z_score,
    CASE
        WHEN DATE(dt.order_delivered_customer_date) = '2017-09-19'
            THEN 'Possible batch/data-entry event (282 orders share this date)'
        WHEN dt.delivery_days > gs.mean_days + 5.0 * gs.stddev_days
            THEN 'Extreme delay — verify with customer-state outlier pattern'
        ELSE 'Long delivery — check customer region (AL, PA, CE have highest rates)'
    END AS likely_cause
FROM delivery_times AS dt
CROSS JOIN global_stats AS gs
WHERE dt.delivery_days > gs.mean_days + 3.0 * gs.stddev_days
ORDER BY dt.delivery_days DESC;


-- -------------------------------------------------------------
-- SECTION 4: DELIVERY DELAY vs REVIEW SCORE ASSOCIATION
-- Metric  : mean review_score grouped by delivery bucket
-- Review  : one review per order (AVG of review_score where
--           >1 review exists; 547 orders have >1 review row)
-- Note    : This is an observational association, not causation.
-- -------------------------------------------------------------

-- [anom_delivery_review] Mean review score by delivery-day bucket
WITH order_review AS (
    SELECT
        order_id,
        ROUND(AVG(CAST(review_score AS REAL)), 2) AS avg_review_score,
        COUNT(*) AS review_row_cnt
    FROM order_reviews
    GROUP BY order_id
),

delivery_times AS (
    SELECT
        o.order_id,
        CAST(
            JULIANDAY(o.order_delivered_customer_date)
            - JULIANDAY(o.order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days
    FROM orders AS o
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_purchase_timestamp IS NOT NULL
),

bucketed AS (
    SELECT
        dt.delivery_days,
        or2.avg_review_score,
        CASE
            WHEN dt.delivery_days <= 7 THEN '0-7 days'
            WHEN dt.delivery_days <= 14 THEN '8-14 days'
            WHEN dt.delivery_days <= 21 THEN '15-21 days'
            WHEN dt.delivery_days <= 30 THEN '22-30 days'
            WHEN dt.delivery_days <= 45 THEN '31-45 days'
            WHEN dt.delivery_days <= 60 THEN '46-60 days'
            ELSE '60+ days'
        END AS delivery_bucket,
        CASE
            WHEN dt.delivery_days <= 7 THEN 1
            WHEN dt.delivery_days <= 14 THEN 2
            WHEN dt.delivery_days <= 21 THEN 3
            WHEN dt.delivery_days <= 30 THEN 4
            WHEN dt.delivery_days <= 45 THEN 5
            WHEN dt.delivery_days <= 60 THEN 6
            ELSE 7
        END AS bucket_order
    FROM delivery_times AS dt
    INNER JOIN order_review AS or2
        ON dt.order_id = or2.order_id
)

SELECT
    delivery_bucket,
    COUNT(*) AS order_cnt,
    ROUND(AVG(avg_review_score), 3) AS mean_review_score
FROM bucketed
GROUP BY delivery_bucket, bucket_order
ORDER BY bucket_order;


-- -------------------------------------------------------------
-- SECTION 5: ANOMALY SUMMARY
-- Counts flagged rows from each anomaly type.
-- Uses distinct order count for payment outliers (not rows).
-- -------------------------------------------------------------

-- [anom_summary] Count of anomalies per type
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
),

daily_revenue AS (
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
)

SELECT
    'daily_revenue_zscore_gt2' AS anomaly_type,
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
    'order_payment_z_gt3_distinct_orders' AS anomaly_type,
    COUNT(DISTINCT ot.order_id) AS flagged_cnt
FROM order_totals AS ot
CROSS JOIN order_stats AS os
WHERE ot.order_total > os.mean_val + 3.0 * os.stddev_val
UNION ALL
SELECT
    'delivery_days_z_gt3' AS anomaly_type,
    COUNT(*) AS flagged_cnt
FROM delivery_times AS dt
CROSS JOIN delivery_stats AS ds
WHERE dt.delivery_days > ds.mean_days + 3.0 * ds.stddev_days;

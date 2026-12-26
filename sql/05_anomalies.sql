-- =============================================================
-- 05_anomalies.sql
-- Purpose : Anomaly flagging
-- Covers  : Daily revenue Z-score anomalies, order-level
--           payment outliers (one row per order), delivery
--           time outliers, delivery vs review score association
-- Note    : SQLite has no native STDDEV function.
--           Population std dev is computed as:
--           SQRT(AVG(x * x) - AVG(x) * AVG(x))
-- Daily anomaly start: 2017-01-05.
--   Pre-2017 delivered days are excluded because there are
--   only 9 sparse days (Oct 2016 and one Dec 2016 day) with
--   a large calendar gap before continuous data begins.
--   Including them would inflate the standard deviation and
--   produce misleading thresholds.
--   From 2017-01-05 onward: 602 calendar days = 602 revenue
--   days (no zero-revenue days in this window).
-- Lower Z-threshold note: mean - 2sd = -R$2,908 < 0, so the
--   Z-score method cannot flag revenue drops.  Drops would
--   require a rolling-median method (computed in Python on
--   the SQL output).
-- Filters : Only 'delivered' orders; payment_value > 0 for revenue
-- Uses    : CTEs, SQRT(), ABS(), JULIANDAY(), DATE()
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: DAILY REVENUE Z-SCORE ANOMALIES
-- Scope   : 2017-01-05 to 2018-08-29 (602 days, all with
--           positive delivered revenue; no zero-revenue days).
-- Method  : Global Z-score on daily revenue within this window.
-- Flag    : z_score > 2.0 (upper tail only; lower threshold
--           is negative so drops cannot be flagged).
-- -------------------------------------------------------------

-- [anom_daily_revenue] Daily revenue with Z-score anomaly flag
WITH analysis_window AS (
    -- 2017-01-05 onward: continuous daily data, no zero-revenue days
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
        AND DATE(o.order_purchase_timestamp) >= '2017-01-05'
    GROUP BY DATE(o.order_purchase_timestamp)
),

global_stats AS (
    SELECT
        AVG(daily_revenue) AS mean_rev,
        SQRT(
            AVG(daily_revenue * daily_revenue)
            - AVG(daily_revenue) * AVG(daily_revenue)
        ) AS stddev_rev
    FROM analysis_window
),

scored AS (
    SELECT
        aw.order_day,
        aw.daily_revenue,
        aw.order_cnt,
        gs.mean_rev,
        gs.stddev_rev,
        ROUND(
            (aw.daily_revenue - gs.mean_rev) / gs.stddev_rev,
            2
        ) AS z_score
    FROM analysis_window AS aw
    CROSS JOIN global_stats AS gs
)

SELECT
    order_day,
    daily_revenue,
    order_cnt,
    z_score,
    ROUND(mean_rev, 2) AS mean_daily_rev,
    ROUND(stddev_rev, 2) AS stddev_daily_rev,
    CASE WHEN z_score > 2.0 THEN 1 ELSE 0 END AS is_anomaly,
    CASE
        WHEN order_day = '2017-11-24'
            THEN 'High — Black Friday 2017'
        WHEN z_score > 2.0 AND STRFTIME('%m-%d', order_day) = '11-25'
            THEN 'High — Saturday after Black Friday 2017'
        WHEN z_score > 2.0 AND STRFTIME('%m', order_day) = '11'
            THEN 'High — November seasonal period'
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
-- Note    : Returns one row per distinct order_id.
--           Primary category = category of the highest-value
--           item in the order.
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
-- Note    : 38 outliers share a 2017-09-19 delivery date
--           (21 of the worst 50); 282 delivered orders in total
--           were recorded as delivered on that date.  This
--           suggests a possible batch/data-entry event.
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
            THEN 'Possible batch/data-entry (38 outliers share this delivery date)'
        WHEN dt.delivery_days > gs.mean_days + 5.0 * gs.stddev_days
            THEN 'Extreme delay — cross-check with customer-state outlier rates'
        ELSE 'Long delivery — customer-state rates highest in AL, PA, CE, SE, RN'
    END AS likely_cause
FROM delivery_times AS dt
CROSS JOIN global_stats AS gs
WHERE dt.delivery_days > gs.mean_days + 3.0 * gs.stddev_days
ORDER BY dt.delivery_days DESC;


-- -------------------------------------------------------------
-- SECTION 4: DELIVERY DELAY vs REVIEW SCORE ASSOCIATION
-- Metric  : mean review_score grouped by delivery bucket
-- Review  : one review per order (AVG where >1 row exists;
--           547 orders have more than one review row).
-- Note    : observational association (Pearson r computed in
--           Python from this query's output); not causation.
-- -------------------------------------------------------------

-- [anom_delivery_review] Mean review score by delivery-day bucket
WITH order_review AS (
    SELECT
        order_id,
        ROUND(AVG(CAST(review_score AS REAL)), 4) AS avg_review_score
    FROM order_reviews
    GROUP BY order_id
),

delivery_bucketed AS (
    SELECT
        o.order_id,
        or2.avg_review_score,
        CAST(
            JULIANDAY(o.order_delivered_customer_date)
            - JULIANDAY(o.order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days,
        CASE
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 7 THEN '0-7 days'
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 14 THEN '8-14 days'
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 21 THEN '15-21 days'
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 30 THEN '22-30 days'
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 45 THEN '31-45 days'
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 60 THEN '46-60 days'
            ELSE '60+ days'
        END AS delivery_bucket,
        CASE
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 7 THEN 1
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 14 THEN 2
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 21 THEN 3
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 30 THEN 4
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 45 THEN 5
            WHEN CAST(
                JULIANDAY(o.order_delivered_customer_date)
                - JULIANDAY(o.order_purchase_timestamp)
                AS INTEGER
            ) <= 60 THEN 6
            ELSE 7
        END AS bucket_order
    FROM orders AS o
    INNER JOIN order_review AS or2
        ON o.order_id = or2.order_id
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_purchase_timestamp IS NOT NULL
)

SELECT
    delivery_bucket,
    COUNT(*) AS order_cnt,
    ROUND(AVG(avg_review_score), 3) AS mean_review_score
FROM delivery_bucketed
GROUP BY delivery_bucket, bucket_order
ORDER BY bucket_order;


-- -------------------------------------------------------------
-- SECTION 5: ANOMALY SUMMARY
-- Daily revenue count uses same 2017-01-05 start as
-- anom_daily_revenue; payment uses distinct orders.
-- -------------------------------------------------------------

-- [anom_summary] Count of anomalies per type
WITH daily_window AS (
    SELECT
        DATE(o.order_purchase_timestamp) AS order_day,
        ROUND(SUM(op.payment_value), 2) AS daily_revenue
    FROM orders AS o
    INNER JOIN order_payments AS op
        ON o.order_id = op.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
        AND DATE(o.order_purchase_timestamp) >= '2017-01-05'
    GROUP BY DATE(o.order_purchase_timestamp)
),

daily_stats AS (
    SELECT
        AVG(daily_revenue) AS mean_rev,
        SQRT(
            AVG(daily_revenue * daily_revenue)
            - AVG(daily_revenue) * AVG(daily_revenue)
        ) AS stddev_rev
    FROM daily_window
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
    'daily_revenue_z_gt2_from_2017-01-05' AS anomaly_type,
    SUM(
        CASE
            WHEN
                (dw.daily_revenue - ds.mean_rev) / ds.stddev_rev > 2.0
                THEN 1
            ELSE 0
        END
    ) AS flagged_cnt
FROM daily_window AS dw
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


-- -------------------------------------------------------------
-- SECTION 6: REVIEW CORRELATION STATS
-- Pearson r between delivery_days and review_score, and
-- mean review score for on-time vs late orders.
-- Computed in SQL so Python does not hardcode the value.
-- late = delivered after order_estimated_delivery_date.
-- -------------------------------------------------------------

-- [anom_review_stats] Correlation components and on-time/late means
WITH order_review AS (
    SELECT
        order_id,
        AVG(CAST(review_score AS REAL)) AS avg_score
    FROM order_reviews
    GROUP BY order_id
),

delivery AS (
    SELECT
        o.order_id,
        CAST(
            JULIANDAY(o.order_delivered_customer_date)
            - JULIANDAY(o.order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days,
        CASE
            WHEN
                JULIANDAY(o.order_delivered_customer_date)
                > JULIANDAY(o.order_estimated_delivery_date)
                THEN 1
            ELSE 0
        END AS is_late
    FROM orders AS o
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_purchase_timestamp IS NOT NULL
        AND o.order_estimated_delivery_date IS NOT NULL
),

joined AS (
    SELECT
        d.delivery_days,
        d.is_late,
        r.avg_score
    FROM delivery AS d
    INNER JOIN order_review AS r
        ON d.order_id = r.order_id
),

stats AS (
    SELECT
        COUNT(*) AS n,
        AVG(CAST(delivery_days AS REAL)) AS mean_x,
        AVG(avg_score) AS mean_y,
        AVG(
            CAST(delivery_days AS REAL) * avg_score
        ) AS mean_xy,
        AVG(
            CAST(delivery_days AS REAL)
            * CAST(delivery_days AS REAL)
        ) AS mean_x2,
        AVG(avg_score * avg_score) AS mean_y2
    FROM joined
)

SELECT
    s.n AS review_order_pairs,
    ROUND(
        (s.mean_xy - s.mean_x * s.mean_y)
        / (
            SQRT(s.mean_x2 - s.mean_x * s.mean_x)
            * SQRT(s.mean_y2 - s.mean_y * s.mean_y)
        ),
        4
    ) AS pearson_r,
    ROUND(
        (SELECT AVG(j.avg_score) AS mean_ontime FROM joined AS j WHERE j.is_late = 0),
        3
    ) AS mean_score_ontime,
    ROUND(
        (SELECT AVG(j.avg_score) AS mean_late FROM joined AS j WHERE j.is_late = 1),
        3
    ) AS mean_score_late,
    ROUND(s.mean_x, 2) AS mean_delivery_days,
    ROUND(
        SQRT(s.mean_x2 - s.mean_x * s.mean_x),
        2
    ) AS stddev_delivery_days
FROM stats AS s;


-- -------------------------------------------------------------
-- SECTION 7: SELLER DELIVERY BASELINE
-- Sellers whose median delivery time exceeds 2x the platform
-- median, and how many distinct orders they cover.
-- Deduplicates to one row per (order_id, seller_id) before
-- computing medians so a multi-item order is not counted twice.
-- Platform median is computed from delivered orders (one row
-- per order) and used as the threshold denominator — no
-- hardcoded values.
-- -------------------------------------------------------------

-- [anom_seller_baseline] Sellers above 2x platform median delivery
WITH one_row_per_order_seller AS (
    -- One row per (order_id, seller_id) pair to avoid fan-out
    SELECT DISTINCT
        o.order_id,
        oi.seller_id,
        CAST(
            JULIANDAY(o.order_delivered_customer_date)
            - JULIANDAY(o.order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days
    FROM orders AS o
    INNER JOIN order_items AS oi
        ON o.order_id = oi.order_id
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_purchase_timestamp IS NOT NULL
),

all_order_days AS (
    -- One row per delivered order for platform median calculation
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

ordered_days AS (
    SELECT
        delivery_days,
        ROW_NUMBER() OVER (ORDER BY delivery_days) AS rn,
        COUNT(*) OVER () AS n_total
    FROM all_order_days
),

platform_median AS (
    -- True median from delivered orders (no hardcoded value)
    SELECT AVG(delivery_days) AS med_days
    FROM ordered_days
    WHERE rn IN ((n_total + 1) / 2, (n_total + 2) / 2)
),

seller_counts AS (
    SELECT
        seller_id,
        COUNT(*) AS n_rows
    FROM one_row_per_order_seller
    GROUP BY seller_id
),

seller_ranked AS (
    SELECT
        s.seller_id,
        s.delivery_days,
        sc.n_rows,
        ROW_NUMBER() OVER (
            PARTITION BY s.seller_id
            ORDER BY s.delivery_days
        ) AS rn
    FROM one_row_per_order_seller AS s
    INNER JOIN seller_counts AS sc
        ON s.seller_id = sc.seller_id
),

seller_median AS (
    SELECT
        seller_id,
        AVG(delivery_days) AS median_delivery_days
    FROM seller_ranked
    WHERE rn IN ((n_rows + 1) / 2, (n_rows + 2) / 2)
    GROUP BY seller_id
),

flagged_sellers AS (
    SELECT sm.seller_id AS flagged_seller_id
    FROM seller_median AS sm
    CROSS JOIN platform_median AS pm
    WHERE sm.median_delivery_days > 2.0 * pm.med_days
),

flagged_orders AS (
    SELECT DISTINCT s.order_id AS order_id
    FROM one_row_per_order_seller AS s
    INNER JOIN flagged_sellers AS fs
        ON s.seller_id = fs.flagged_seller_id
)

SELECT
    ROUND(pm.med_days, 1) AS platform_median_days,
    (SELECT COUNT(*) AS flagged_cnt FROM flagged_sellers) AS sellers_flagged,
    (SELECT COUNT(*) AS flagged_cnt FROM flagged_orders) AS orders_covered
FROM platform_median AS pm;


-- -------------------------------------------------------------
-- SECTION 8: CUSTOMER-STATE DELIVERY OUTLIER RATES
-- For the top 3 worst customer states by outlier rate.
-- Used by run_recommendations() so the numbers are not hardcoded.
-- -------------------------------------------------------------

-- [anom_state_outlier_rates] Top 3 customer states by delivery outlier rate
WITH delivery_times AS (
    SELECT
        c.customer_state,
        CAST(
            JULIANDAY(o.order_delivered_customer_date)
            - JULIANDAY(o.order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_purchase_timestamp IS NOT NULL
),

global_stats AS (
    SELECT
        AVG(delivery_days) AS mean_days,
        SQRT(
            AVG(delivery_days * delivery_days)
            - AVG(delivery_days) * AVG(delivery_days)
        ) AS stddev_days
    FROM delivery_times
),

state_rates AS (
    SELECT
        dt.customer_state,
        COUNT(*) AS total_orders,
        SUM(
            CASE
                WHEN dt.delivery_days > gs.mean_days + 3.0 * gs.stddev_days
                    THEN 1
                ELSE 0
            END
        ) AS outlier_orders,
        ROUND(
            100.0
            * SUM(
                CASE
                    WHEN dt.delivery_days > gs.mean_days + 3.0 * gs.stddev_days
                        THEN 1
                    ELSE 0
                END
            )
            / COUNT(*),
            2
        ) AS outlier_rate_pct
    FROM delivery_times AS dt
    CROSS JOIN global_stats AS gs
    GROUP BY dt.customer_state
    HAVING total_orders >= 100
)

SELECT
    customer_state,
    total_orders,
    outlier_orders,
    outlier_rate_pct
FROM state_rates
ORDER BY outlier_rate_pct DESC
LIMIT 3;

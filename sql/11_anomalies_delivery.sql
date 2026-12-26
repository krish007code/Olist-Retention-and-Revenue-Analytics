-- 11_anomalies_delivery.sql
-- Delivery time outliers, delivery vs review score, seller baseline, state rates.
-- Uses population std dev: SQRT(AVG(x * x) - AVG(x) * AVG(x)).

-- [anom_delivery_outliers] Unusually long delivery times (> mean + 3 * stddev)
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

-- [anom_delivery_review] Mean review score by delivery-day bucket
-- Observational association (Pearson r is computed in anom_review_stats).
WITH order_review AS (
    SELECT
        order_id,
        ROUND(AVG(CAST(review_score AS REAL)), 4) AS avg_review_score
    FROM order_reviews
    GROUP BY order_id
),

delivery_base AS (
    SELECT
        o.order_id,
        or2.avg_review_score,
        CAST(
            JULIANDAY(o.order_delivered_customer_date)
            - JULIANDAY(o.order_purchase_timestamp)
            AS INTEGER
        ) AS delivery_days
    FROM orders AS o
    INNER JOIN order_review AS or2
        ON o.order_id = or2.order_id
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_purchase_timestamp IS NOT NULL
),

delivery_bucketed AS (
    SELECT
        order_id,
        avg_review_score,
        delivery_days,
        CASE
            WHEN delivery_days <= 7 THEN '0-7 days'
            WHEN delivery_days <= 14 THEN '8-14 days'
            WHEN delivery_days <= 21 THEN '15-21 days'
            WHEN delivery_days <= 30 THEN '22-30 days'
            WHEN delivery_days <= 45 THEN '31-45 days'
            WHEN delivery_days <= 60 THEN '46-60 days'
            ELSE '60+ days'
        END AS delivery_bucket,
        CASE
            WHEN delivery_days <= 7 THEN 1
            WHEN delivery_days <= 14 THEN 2
            WHEN delivery_days <= 21 THEN 3
            WHEN delivery_days <= 30 THEN 4
            WHEN delivery_days <= 45 THEN 5
            WHEN delivery_days <= 60 THEN 6
            ELSE 7
        END AS bucket_order
    FROM delivery_base
)

SELECT
    delivery_bucket,
    COUNT(*) AS order_cnt,
    ROUND(AVG(avg_review_score), 3) AS mean_review_score
FROM delivery_bucketed
GROUP BY delivery_bucket, bucket_order
ORDER BY bucket_order;

-- [anom_review_stats] Pearson r and on-time vs late mean review scores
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

-- [anom_seller_baseline] Sellers above 2x platform median delivery
-- Deduplicates to one row per (order_id, seller_id) before computing medians.
WITH one_row_per_order_seller AS (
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

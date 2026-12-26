-- 12_anomalies_summary.sql
-- Anomaly counts by type (matches thresholds in files 09, 10, and 11).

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

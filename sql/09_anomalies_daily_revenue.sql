-- 09_anomalies_daily_revenue.sql
-- Daily delivered revenue Z-score spikes (z > 2.0) from 2017-01-05 onward.
-- Pre-2017 sparse days (9 days) are excluded; lower Z-threshold is < 0.

-- [anom_daily_revenue] Daily revenue with Z-score anomaly flag
WITH analysis_window AS (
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

-- 10_anomalies_payment_outliers.sql
-- Delivered orders whose total payment exceeds mean + 3 * stddev (1 row/order).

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

-- 04_revenue_trends.sql
-- Monthly revenue, MoM growth, Jan-to-Nov 2017 growth ratio, and AOV.
-- Filter: delivered orders with payment_value > 0.

-- [rev_monthly] Monthly revenue and month-over-month growth rate
WITH delivered_payments AS (
    SELECT
        op.order_id,
        op.payment_value,
        STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
),

monthly_totals AS (
    SELECT
        order_month,
        ROUND(SUM(payment_value), 2) AS monthly_revenue,
        COUNT(DISTINCT order_id) AS order_cnt
    FROM delivered_payments
    GROUP BY order_month
),

with_prev AS (
    SELECT
        order_month,
        monthly_revenue,
        order_cnt,
        LAG(monthly_revenue) OVER (
            ORDER BY order_month
        ) AS prev_month_revenue
    FROM monthly_totals
)

SELECT
    order_month,
    monthly_revenue,
    order_cnt,
    prev_month_revenue,
    ROUND(
        100.0 * (monthly_revenue - prev_month_revenue) / prev_month_revenue,
        2
    ) AS mom_growth_pct
FROM with_prev
ORDER BY order_month;

-- [rev_growth_ratio] Jan-2017 to Nov-2017 revenue ratio
WITH monthly AS (
    SELECT
        STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month,
        ROUND(SUM(op.payment_value), 2) AS monthly_revenue
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY order_month
)

SELECT
    MAX(CASE WHEN order_month = '2017-01' THEN monthly_revenue END) AS jan_2017_revenue,
    MAX(CASE WHEN order_month = '2017-11' THEN monthly_revenue END) AS nov_2017_revenue,
    ROUND(
        MAX(CASE WHEN order_month = '2017-11' THEN monthly_revenue END)
        / MAX(CASE WHEN order_month = '2017-01' THEN monthly_revenue END),
        2
    ) AS growth_ratio
FROM monthly;

-- [rev_aov] Monthly average order value
WITH order_totals AS (
    SELECT
        op.order_id,
        SUM(op.payment_value) AS order_value,
        STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY op.order_id, order_month
)

SELECT
    order_month,
    ROUND(AVG(order_value), 2) AS avg_order_value,
    COUNT(order_id) AS order_cnt,
    ROUND(MIN(order_value), 2) AS min_order_value,
    ROUND(MAX(order_value), 2) AS max_order_value
FROM order_totals
GROUP BY order_month
ORDER BY order_month;

-- [rev_overall_aov] Overall AOV across all delivered-revenue months
WITH order_totals AS (
    SELECT
        op.order_id,
        SUM(op.payment_value) AS order_value
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY op.order_id
)

SELECT
    ROUND(SUM(order_value), 2) AS total_revenue,
    COUNT(order_id) AS total_orders,
    ROUND(SUM(order_value) / COUNT(order_id), 2) AS overall_aov,
    COUNT(DISTINCT order_id) AS distinct_orders
FROM order_totals;

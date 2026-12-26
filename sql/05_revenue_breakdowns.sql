-- 05_revenue_breakdowns.sql
-- Revenue by product category (allocated to avoid fan-out) and customer state.
-- Filter: delivered orders with payment_value > 0.

-- [rev_by_category] Revenue by product category (English names)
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

item_totals AS (
    SELECT
        oi.order_id,
        oi.product_id,
        oi.price + oi.freight_value AS item_value,
        SUM(oi.price + oi.freight_value) OVER (
            PARTITION BY oi.order_id
        ) AS order_item_total
    FROM order_items AS oi
    INNER JOIN order_totals AS ot
        ON oi.order_id = ot.order_id
),

item_allocated AS (
    SELECT
        it.order_id,
        COALESCE(
            ct.product_category_name_english, 'uncategorised'
        ) AS category_en,
        ot.order_total * (it.item_value / it.order_item_total) AS alloc_rev
    FROM item_totals AS it
    INNER JOIN order_totals AS ot
        ON it.order_id = ot.order_id
    LEFT JOIN products AS p
        ON it.product_id = p.product_id
    LEFT JOIN category_translation AS ct
        ON p.product_category_name = ct.product_category_name
),

category_revenue AS (
    SELECT
        category_en,
        ROUND(SUM(alloc_rev), 2) AS total_revenue,
        COUNT(DISTINCT order_id) AS order_cnt
    FROM item_allocated
    GROUP BY category_en
)

SELECT
    category_en,
    total_revenue,
    order_cnt,
    ROUND(
        100.0 * total_revenue / SUM(total_revenue) OVER (),
        2
    ) AS revenue_share_pct,
    RANK() OVER (ORDER BY total_revenue DESC) AS revenue_rank
FROM category_revenue
ORDER BY total_revenue DESC;

-- [rev_by_state] Revenue and order count by customer state
WITH order_state AS (
    SELECT
        o.order_id,
        c.customer_state,
        SUM(op.payment_value) AS order_value
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    INNER JOIN order_payments AS op
        ON o.order_id = op.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY o.order_id, c.customer_state
)

SELECT
    customer_state,
    ROUND(SUM(order_value), 2) AS total_revenue,
    COUNT(DISTINCT order_id) AS order_cnt,
    ROUND(AVG(order_value), 2) AS avg_order_value,
    ROUND(
        100.0 * SUM(order_value) / SUM(SUM(order_value)) OVER (),
        2
    ) AS revenue_share_pct
FROM order_state
GROUP BY customer_state
ORDER BY total_revenue DESC;

-- =============================================================
-- 02_revenue.sql
-- Purpose : Revenue metrics — all aggregations defined here
-- Covers  : Monthly trend, MoM growth, by category, by state,
--           average order value, overall growth ratio
-- Fix     : Category revenue previously had an order_items x
--           order_payments fan-out (+28.2%).  Fixed by aggregating
--           payment per order first, then allocating each order's
--           payment across its items proportionally by
--           (price + freight_value).
-- Filters : Only 'delivered' orders; payment_value > 0
-- Uses    : CTEs, LAG() window function, multi-table JOINs
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: MONTHLY REVENUE TREND + MOM GROWTH
-- Metric  : monthly_revenue = SUM(payment_value) for all
--           delivered orders in a calendar month
-- MoM growth = (this_month - last_month) / last_month * 100
-- -------------------------------------------------------------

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
)

SELECT
    order_month,
    monthly_revenue,
    order_cnt,
    LAG(monthly_revenue) OVER (
        ORDER BY order_month
    ) AS prev_month_revenue,
    ROUND(
        100.0
        * (
            monthly_revenue
            - LAG(monthly_revenue) OVER (ORDER BY order_month)
        )
        / LAG(monthly_revenue) OVER (ORDER BY order_month),
        2
    ) AS mom_growth_pct
FROM monthly_totals
ORDER BY order_month;


-- -------------------------------------------------------------
-- SECTION 2: OVERALL REVENUE GROWTH RATIO (Jan 2017 -> Nov 2017)
-- Metric  : nov17_revenue / jan17_revenue
-- Printed in eda.py so the README number is reproducible.
-- -------------------------------------------------------------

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


-- -------------------------------------------------------------
-- SECTION 3: REVENUE BY PRODUCT CATEGORY — FAN-OUT SAFE
-- Method  : Aggregate payment per order first (order_total).
--           Then allocate each order's payment to categories
--           proportionally by item (price + freight_value).
--           This avoids the items x payments row multiplication
--           that inflated totals by 28.2% in the previous version.
-- Metric  : allocated_revenue = order_total * item_share
--           where item_share = item_(price+freight) / order_item_total
-- -------------------------------------------------------------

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


-- -------------------------------------------------------------
-- SECTION 4: REVENUE BY CUSTOMER STATE
-- Metric  : total payment value per state for delivered orders
-- Columns : order_cnt = distinct delivered orders (not payment rows)
--           avg_order_value = order-level average (not payment-row average)
-- -------------------------------------------------------------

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


-- -------------------------------------------------------------
-- SECTION 5: AVERAGE ORDER VALUE OVER TIME
-- Metric  : AOV = SUM(payment_value) / COUNT(DISTINCT order_id)
--           per calendar month, for delivered orders only.
--           Payment rows summed per order first to handle
--           instalments correctly.
-- Also    : overall_aov = total revenue / total distinct orders
--           across all 22 delivered-revenue months.
-- -------------------------------------------------------------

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

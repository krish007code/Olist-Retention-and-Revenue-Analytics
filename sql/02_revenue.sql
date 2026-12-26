-- =============================================================
-- 02_revenue.sql
-- Purpose : Revenue metrics — every aggregation defined here
-- Covers  : Monthly trend, MoM growth rate, revenue by
--           product category, revenue by customer state,
--           average order value over time
-- Filters : Only 'delivered' orders; payment_value > 0
--           (audit 01 found 9 zero-value payments excluded here)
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
-- SECTION 2: REVENUE BY PRODUCT CATEGORY
-- Metric  : total revenue attributed to each English category
--           name, ranked descending
-- Join    : order_items → products → category_translation
-- -------------------------------------------------------------

-- [rev_by_category] Revenue by product category (English names)
WITH delivered_orders AS (
    SELECT order_id
    FROM orders
    WHERE order_status = 'delivered'
),

category_revenue AS (
    SELECT
        COALESCE(
            ct.product_category_name_english, 'uncategorised'
        ) AS category_en,
        ROUND(SUM(op.payment_value), 2) AS total_revenue,
        COUNT(DISTINCT oi.order_id) AS order_cnt,
        ROUND(AVG(op.payment_value), 2) AS avg_order_value
    FROM order_items AS oi
    INNER JOIN delivered_orders AS d
        ON oi.order_id = d.order_id
    INNER JOIN order_payments AS op
        ON oi.order_id = op.order_id
    INNER JOIN products AS p
        ON oi.product_id = p.product_id
    LEFT JOIN category_translation AS ct
        ON p.product_category_name = ct.product_category_name
    WHERE op.payment_value > 0
    GROUP BY category_en
)

SELECT
    category_en,
    total_revenue,
    order_cnt,
    avg_order_value,
    ROUND(
        100.0 * total_revenue / SUM(total_revenue) OVER (),
        2
    ) AS revenue_share_pct,
    RANK() OVER (ORDER BY total_revenue DESC) AS revenue_rank
FROM category_revenue
ORDER BY total_revenue DESC;


-- -------------------------------------------------------------
-- SECTION 3: REVENUE BY CUSTOMER STATE
-- Metric  : total revenue per Brazilian state, with share
-- Join    : orders → customers (state from customers table)
-- -------------------------------------------------------------

-- [rev_by_state] Revenue and order count by customer state
WITH delivered_payments AS (
    SELECT
        op.payment_value,
        c.customer_state
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
)

SELECT
    customer_state,
    ROUND(SUM(payment_value), 2) AS total_revenue,
    COUNT(*) AS payment_cnt,
    ROUND(AVG(payment_value), 2) AS avg_payment,
    ROUND(
        100.0 * SUM(payment_value) / SUM(SUM(payment_value)) OVER (),
        2
    ) AS revenue_share_pct
FROM delivered_payments
GROUP BY customer_state
ORDER BY total_revenue DESC;


-- -------------------------------------------------------------
-- SECTION 4: AVERAGE ORDER VALUE OVER TIME
-- Metric  : AOV = SUM(payment_value) / COUNT(DISTINCT order_id)
--           per calendar month, for delivered orders only
-- Separate from monthly_revenue because an order can have
-- multiple payment rows (instalments); we sum per order first.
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


-- -------------------------------------------------------------
-- SECTION 5: TOP 10 REVENUE MONTHS — QUICK REFERENCE
-- Used for annotation on the trend chart.
-- -------------------------------------------------------------

-- [rev_top10_months] Top 10 months by revenue
WITH delivered_payments AS (
    SELECT
        op.payment_value,
        STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM order_payments AS op
    INNER JOIN orders AS o
        ON op.order_id = o.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
)

SELECT
    order_month,
    ROUND(SUM(payment_value), 2) AS monthly_revenue
FROM delivered_payments
GROUP BY order_month
ORDER BY monthly_revenue DESC
LIMIT 10;

-- =============================================================
-- 04_cohort.sql
-- Purpose : Cohort retention table — definition lives here
-- Covers  : First-purchase-month cohorts, retention % at
--           month ages 0 through 12, cohort size
-- Definition: cohort_month = calendar month of a customer's
--             first ever delivered order.
--             month_age = months between cohort_month and
--             the month of a subsequent delivered order.
--             retention_pct = customers active at month_age /
--             cohort_size * 100
-- Key     : Uses customer_unique_id so the same person is
--           tracked across multiple order_id rows.
--           Month arithmetic uses SUBSTR on YYYY-MM strings
--           because SQLite STRFTIME requires full dates.
-- Filters : Only 'delivered' orders.
--           Caps at month_age <= 12 (most cohorts expire by 6).
-- Uses    : CTEs, STRFTIME(), SUBSTR(), MIN() OVER, GROUP BY
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: COHORT BASE TABLE
-- Each row = one unique customer + their cohort month +
-- every subsequent month they placed a delivered order.
-- -------------------------------------------------------------

-- [cohort_activity] Raw cohort activity per customer per month
WITH first_orders AS (
    SELECT
        c.customer_unique_id,
        STRFTIME(
            '%Y-%m',
            MIN(o.order_purchase_timestamp)
        ) AS cohort_month
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),

all_orders AS (
    SELECT
        c.customer_unique_id,
        STRFTIME(
            '%Y-%m', o.order_purchase_timestamp
        ) AS order_month
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, order_month
),

cohort_joined AS (
    SELECT
        fo.customer_unique_id,
        fo.cohort_month,
        ao.order_month,
        (
            (
                CAST(SUBSTR(ao.order_month, 1, 4) AS INTEGER)
                - CAST(SUBSTR(fo.cohort_month, 1, 4) AS INTEGER)
            ) * 12
            + CAST(SUBSTR(ao.order_month, 6, 2) AS INTEGER)
            - CAST(SUBSTR(fo.cohort_month, 6, 2) AS INTEGER)
        ) AS month_age
    FROM first_orders AS fo
    INNER JOIN all_orders AS ao
        ON fo.customer_unique_id = ao.customer_unique_id
)

SELECT
    cohort_month,
    month_age,
    COUNT(DISTINCT customer_unique_id) AS active_customers
FROM cohort_joined
WHERE month_age <= 12
GROUP BY cohort_month, month_age
ORDER BY cohort_month, month_age;


-- -------------------------------------------------------------
-- SECTION 2: COHORT SIZE
-- Number of unique customers whose first delivered order
-- falls in each cohort month.  Used to calculate retention %.
-- Python divides cohort_activity / cohort_size to get the %.
-- -------------------------------------------------------------

-- [cohort_sizes] Unique customers per cohort month
WITH first_orders AS (
    SELECT
        c.customer_unique_id,
        STRFTIME(
            '%Y-%m',
            MIN(o.order_purchase_timestamp)
        ) AS cohort_month
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)

SELECT
    cohort_month,
    COUNT(DISTINCT customer_unique_id) AS cohort_size
FROM first_orders
GROUP BY cohort_month
ORDER BY cohort_month;

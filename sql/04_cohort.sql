-- =============================================================
-- 04_cohort.sql
-- Purpose : Cohort retention table — definition lives here
-- Covers  : First-purchase-month cohorts, retention % at
--           calendar-month ages 0 through 12, cohort size
-- Definition: cohort_month = calendar month of a customer's
--             first ever delivered order.
--             month_age = calendar months between cohort_month
--             and the month of a subsequent delivered order
--             (NOT rolling 30 days).  A customer returning on
--             day 58 of a cohort appears in month_age=1 if
--             their return falls in the same calendar month as
--             month 1, or month_age=2 otherwise.
--             retention_pct = active_customers / cohort_size * 100
--             computed in Python after the two queries below.
-- Exclusions: Cohorts with size < 50 are flagged via cohort_size
--             and excluded from summary averages in Python.
--             2016-09 (size 1) and 2016-12 (size 1) are tiny
--             and their month-1 figures are not representative.
-- Key     : Uses customer_unique_id so the same person is
--           tracked across multiple order_id rows.
--           Month arithmetic uses SUBSTR on YYYY-MM strings
--           because SQLite STRFTIME('%Y','YYYY-MM') returns NULL.
-- Filters : Only 'delivered' orders.
--           Caps at month_age <= 12.
-- Uses    : CTEs, STRFTIME(), SUBSTR(), GROUP BY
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
-- falls in each cohort month.
-- cohort_size is used by Python to compute retention_pct.
-- Cohorts with size < 50 should be excluded from summary
-- averages (2016-09 size=1, 2016-12 size=1 are not meaningful).
-- -------------------------------------------------------------

-- [cohort_sizes] Unique customers and size flag per cohort month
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
    COUNT(DISTINCT customer_unique_id) AS cohort_size,
    CASE
        WHEN COUNT(DISTINCT customer_unique_id) < 50 THEN 1
        ELSE 0
    END AS tiny_cohort_flag
FROM first_orders
GROUP BY cohort_month
ORDER BY cohort_month;

-- =============================================================
-- 04_cohort.sql
-- Purpose : Cohort retention table — all definitions here
-- Covers  : First-purchase-month cohorts, cohort sizes,
--           retention % at calendar-month ages 0 through 12
-- Definition: cohort_month = calendar month of a customer's
--             first ever delivered order.
--             month_age = calendar months between cohort_month
--             and the month of a subsequent delivered order
--             (NOT rolling 30 days; a customer returning on
--             day 58 may appear in month_age=1 or 2 depending
--             on which calendar month they fall in).
--             retention_pct = active_customers / cohort_size * 100
--             computed in SQL (cohort_retention block below).
-- Exclusions: Cohorts with size < 50 are flagged as tiny and
--             excluded from summary averages.
--             2016-09 (size=1) and 2016-12 (size=1) are tiny.
--             2016-10 has no month-1 observation (no customer
--             returned in Nov 2016).
--             2018-08 has only month 0 (dropped from heatmap).
-- Key     : Uses customer_unique_id.
--           Month arithmetic uses SUBSTR on YYYY-MM strings
--           because SQLite STRFTIME('%Y','YYYY-MM') returns NULL.
-- Filters : Only 'delivered' orders.  Caps at month_age <= 12.
-- Uses    : CTEs, STRFTIME(), SUBSTR(), GROUP BY
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: COHORT SIZES
-- Number of unique customers per first-purchase month.
-- tiny_cohort_flag = 1 when size < 50 (exclude from averages).
-- This CTE is defined once and referenced by other sections.
-- -------------------------------------------------------------

-- [cohort_sizes] Unique customers and tiny flag per cohort month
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


-- -------------------------------------------------------------
-- SECTION 2: COHORT ACTIVITY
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
-- SECTION 3: COHORT RETENTION PERCENT
-- retention_pct = active_customers / cohort_size * 100
-- Computed in SQL so Python does not recalculate.
-- Only cohorts with tiny_cohort_flag = 0 are included in the
-- avg_month1_retention summary (computed in Python from this
-- output).
-- -------------------------------------------------------------

-- [cohort_retention] Retention % per cohort per month age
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

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(DISTINCT customer_unique_id) AS cohort_size,
        CASE
            WHEN COUNT(DISTINCT customer_unique_id) < 50 THEN 1
            ELSE 0
        END AS tiny_cohort_flag
    FROM first_orders
    GROUP BY cohort_month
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
),

activity AS (
    SELECT
        cohort_month,
        month_age,
        COUNT(DISTINCT customer_unique_id) AS active_customers
    FROM cohort_joined
    WHERE month_age <= 12
    GROUP BY cohort_month, month_age
)

SELECT
    a.cohort_month,
    a.month_age,
    a.active_customers,
    cs.cohort_size,
    cs.tiny_cohort_flag,
    ROUND(
        100.0 * a.active_customers / cs.cohort_size,
        2
    ) AS retention_pct
FROM activity AS a
INNER JOIN cohort_sizes AS cs
    ON a.cohort_month = cs.cohort_month
ORDER BY a.cohort_month, a.month_age;

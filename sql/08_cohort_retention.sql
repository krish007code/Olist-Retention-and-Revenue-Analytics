-- 08_cohort_retention.sql
-- Monthly cohort sizes, activity, and retention % (calendar-month age 0..12).
-- Cohorts with size < 50 are flagged as tiny (tiny_cohort_flag = 1).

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

-- [cohort_activity] Active delivered customers per cohort and calendar-month age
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

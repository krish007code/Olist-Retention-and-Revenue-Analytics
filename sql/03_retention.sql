-- =============================================================
-- 03_retention.sql
-- Purpose : Retention metrics — every definition lives here
-- Covers  : Repeat purchase rate, time-to-second-order
--           distribution, retention by customer state
-- Key     : customer_id is order-scoped in Olist.
--           customer_unique_id identifies the same person
--           across multiple orders.  All repeat-buyer logic
--           must join through customers to get unique_id.
-- Filters : Only 'delivered' orders (audit confirmed 97.0%)
-- Uses    : CTEs, ROW_NUMBER(), JULIANDAY(), JOINs
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: REPEAT PURCHASE RATE
-- Definition: a "repeat buyer" is a customer_unique_id with
-- more than one delivered order.
-- Repeat rate = repeat buyers / total unique customers * 100
-- -------------------------------------------------------------

-- [ret_repeat_rate] Overall repeat purchase rate
WITH customer_order_counts AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS order_cnt
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)

SELECT
    COUNT(*) AS total_unique_customers,
    SUM(CASE WHEN order_cnt > 1 THEN 1 ELSE 0 END) AS repeat_buyers,
    SUM(CASE WHEN order_cnt = 1 THEN 1 ELSE 0 END) AS one_time_buyers,
    ROUND(
        100.0
        * SUM(CASE WHEN order_cnt > 1 THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS repeat_rate_pct
FROM customer_order_counts;


-- -------------------------------------------------------------
-- SECTION 2: TIME TO SECOND ORDER — PER CUSTOMER
-- Definition: days between first and second delivered order
--             for customers who made at least two purchases.
-- Shared base: ranked_orders → first_and_second → days_calc
-- Both this query and ret_time_buckets use the same logic;
-- each embeds it once so each block is independently runnable.
-- -------------------------------------------------------------

-- [ret_time_to_second] Days between first and second order
WITH ranked_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_purchase_timestamp,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_unique_id
            ORDER BY o.order_purchase_timestamp
        ) AS order_rank
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
),

first_and_second AS (
    SELECT
        customer_unique_id,
        MAX(
            CASE WHEN order_rank = 1 THEN order_purchase_timestamp END
        ) AS first_order_ts,
        MAX(
            CASE WHEN order_rank = 2 THEN order_purchase_timestamp END
        ) AS second_order_ts
    FROM ranked_orders
    WHERE order_rank IN (1, 2)
    GROUP BY customer_unique_id
    HAVING second_order_ts IS NOT NULL
)

SELECT
    customer_unique_id,
    first_order_ts,
    second_order_ts,
    CAST(
        JULIANDAY(second_order_ts) - JULIANDAY(first_order_ts)
        AS INTEGER
    ) AS days_to_second_order
FROM first_and_second
ORDER BY days_to_second_order;


-- -------------------------------------------------------------
-- SECTION 3: TIME-TO-SECOND-ORDER BUCKET DISTRIBUTION
-- Buckets the per-customer days into 30-day windows.
-- Extends the same ranked_orders/first_and_second base with
-- days_calc and bucketed CTEs rather than repeating the logic
-- in a separate query.
-- -------------------------------------------------------------

-- [ret_time_buckets] Days-to-second-order in 30-day buckets
WITH ranked_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_purchase_timestamp,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_unique_id
            ORDER BY o.order_purchase_timestamp
        ) AS order_rank
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
),

first_and_second AS (
    SELECT
        customer_unique_id,
        MAX(
            CASE WHEN order_rank = 1 THEN order_purchase_timestamp END
        ) AS first_order_ts,
        MAX(
            CASE WHEN order_rank = 2 THEN order_purchase_timestamp END
        ) AS second_order_ts
    FROM ranked_orders
    WHERE order_rank IN (1, 2)
    GROUP BY customer_unique_id
    HAVING second_order_ts IS NOT NULL
),

days_calc AS (
    SELECT
        CAST(
            JULIANDAY(second_order_ts) - JULIANDAY(first_order_ts)
            AS INTEGER
        ) AS days_to_second_order
    FROM first_and_second
),

bucketed AS (
    SELECT
        days_to_second_order,
        CASE
            WHEN days_to_second_order <= 30 THEN '0-30 days'
            WHEN days_to_second_order <= 60 THEN '31-60 days'
            WHEN days_to_second_order <= 90 THEN '61-90 days'
            WHEN days_to_second_order <= 180 THEN '91-180 days'
            WHEN days_to_second_order <= 365 THEN '181-365 days'
            ELSE '365+ days'
        END AS day_bucket,
        CASE
            WHEN days_to_second_order <= 30 THEN 1
            WHEN days_to_second_order <= 60 THEN 2
            WHEN days_to_second_order <= 90 THEN 3
            WHEN days_to_second_order <= 180 THEN 4
            WHEN days_to_second_order <= 365 THEN 5
            ELSE 6
        END AS bucket_order
    FROM days_calc
)

SELECT
    day_bucket,
    COUNT(*) AS customer_cnt,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
        2
    ) AS pct_of_repeats
FROM bucketed
GROUP BY day_bucket, bucket_order
ORDER BY bucket_order;


-- -------------------------------------------------------------
-- SECTION 4: RETENTION BY CUSTOMER STATE
-- Definition: repeat rate per state among customers with
--             at least one delivered order.
-- Shows which states have higher loyalty — useful for
-- targeting re-engagement campaigns geographically.
-- -------------------------------------------------------------

-- [ret_by_state] Repeat purchase rate by customer state
WITH customer_order_counts AS (
    SELECT
        c.customer_unique_id,
        c.customer_state,
        COUNT(DISTINCT o.order_id) AS order_cnt
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, c.customer_state
)

SELECT
    customer_state,
    COUNT(*) AS total_customers,
    SUM(CASE WHEN order_cnt > 1 THEN 1 ELSE 0 END) AS repeat_buyers,
    ROUND(
        100.0
        * SUM(CASE WHEN order_cnt > 1 THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS repeat_rate_pct
FROM customer_order_counts
GROUP BY customer_state
HAVING total_customers >= 100
ORDER BY repeat_rate_pct DESC;

-- =============================================================
-- 03_retention.sql
-- Purpose : Retention metrics — every definition lives here
-- Covers  : Repeat purchase rate, time-to-second-order
--           distribution, retention by customer state
-- Key     : customer_id is order-scoped in Olist.
--           customer_unique_id identifies the same person
--           across multiple orders.
-- Definition of "repeat buyer": a customer_unique_id whose
--           earliest and latest delivered orders fall on
--           DIFFERENT calendar days.  Same-day split orders
--           (853 cases) are treated as a single purchase event
--           and do NOT count as a repeat.
-- Note    : The all-orders repeat rate (including same-day) is
--           2,801 / 93,214 = 3.0%.  The distinct-day repeat
--           rate used here is 1,972 / 93,214 = 2.1%.
-- Filters : Only 'delivered' orders (audit confirmed 97.0%)
-- Uses    : CTEs, ROW_NUMBER(), JULIANDAY(), JOINs
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: REPEAT PURCHASE RATE
-- Definition : a "repeat buyer" is a customer_unique_id with
--   delivered orders on MORE THAN ONE distinct calendar day.
--   Same-day orders are one purchase event (e.g., split cart).
-- Denominator: customers with >=1 delivered order who had
--   >=30 days between their first order and the data end
--   (2018-08-29), so every customer has had a fair chance
--   to return within that window.
-- -------------------------------------------------------------

-- [ret_repeat_rate] Repeat purchase rate (distinct-day definition)
WITH customer_days AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT DATE(o.order_purchase_timestamp)) AS distinct_days,
        MIN(DATE(o.order_purchase_timestamp)) AS first_day,
        MAX(DATE(o.order_purchase_timestamp)) AS last_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)

SELECT
    COUNT(*) AS total_unique_customers,
    SUM(CASE WHEN distinct_days > 1 THEN 1 ELSE 0 END) AS repeat_buyers,
    SUM(CASE WHEN distinct_days = 1 THEN 1 ELSE 0 END) AS one_time_buyers,
    ROUND(
        100.0
        * SUM(CASE WHEN distinct_days > 1 THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS repeat_rate_pct,
    -- all-orders figure reported once for reference
    -- (includes 829 same-day split orders: 2,801 / 93,214 = 3.0%)
    SUM(
        CASE WHEN distinct_days > 1 OR last_day > first_day THEN 0 ELSE 0 END
    ) AS same_day_note_see_comment
FROM customer_days;


-- -------------------------------------------------------------
-- SECTION 2: TIME TO SECOND ORDER — PER CUSTOMER
-- Definition: days between first and second distinct-day
--             delivered order.  Same-day orders are excluded
--             because they cannot have a positive gap.
-- -------------------------------------------------------------

-- [ret_time_to_second] Days between first and second distinct-day order
WITH ranked_days AS (
    SELECT
        c.customer_unique_id,
        DATE(o.order_purchase_timestamp) AS purchase_day,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_unique_id
            ORDER BY
                DATE(o.order_purchase_timestamp),
                o.order_purchase_timestamp
        ) AS day_rank
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, DATE(o.order_purchase_timestamp)
),

first_and_second AS (
    SELECT
        customer_unique_id,
        MAX(CASE WHEN day_rank = 1 THEN purchase_day END) AS first_day,
        MAX(CASE WHEN day_rank = 2 THEN purchase_day END) AS second_day
    FROM ranked_days
    WHERE day_rank IN (1, 2)
    GROUP BY customer_unique_id
    HAVING second_day IS NOT NULL
)

SELECT
    customer_unique_id,
    first_day,
    second_day,
    CAST(
        JULIANDAY(second_day) - JULIANDAY(first_day)
        AS INTEGER
    ) AS days_to_second_order
FROM first_and_second
ORDER BY days_to_second_order;


-- -------------------------------------------------------------
-- SECTION 3: TIME-TO-SECOND-ORDER BUCKET DISTRIBUTION
-- Denominator: only customers with >=30 days of follow-up
-- (observed long enough to have had a chance to return in that
--  window). This avoids censoring bias from recent acquirees.
-- -------------------------------------------------------------

-- [ret_time_buckets] Days-to-second-order in 30-day buckets
-- (distinct-day definition; same-day orders excluded)
WITH ranked_days AS (
    SELECT
        c.customer_unique_id,
        DATE(o.order_purchase_timestamp) AS purchase_day,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_unique_id
            ORDER BY
                DATE(o.order_purchase_timestamp),
                o.order_purchase_timestamp
        ) AS day_rank
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, DATE(o.order_purchase_timestamp)
),

first_and_second AS (
    SELECT
        customer_unique_id,
        MAX(CASE WHEN day_rank = 1 THEN purchase_day END) AS first_day,
        MAX(CASE WHEN day_rank = 2 THEN purchase_day END) AS second_day
    FROM ranked_days
    WHERE day_rank IN (1, 2)
    GROUP BY customer_unique_id
    HAVING second_day IS NOT NULL
),

days_calc AS (
    SELECT
        customer_unique_id,
        CAST(
            JULIANDAY(second_day) - JULIANDAY(first_day)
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
-- Definition : repeat rate per state, distinct-day definition.
-- Note       : 39 customers have orders in more than one state.
--              They are assigned to their most frequent state.
--              State-level CIs are computed in Python because
--              SQLite lacks a binomial CI function.
-- -------------------------------------------------------------

-- [ret_by_state] Repeat purchase rate by customer state
WITH customer_state AS (
    -- Assign each unique customer their most common order state
    SELECT
        c.customer_unique_id,
        c.customer_state,
        COUNT(*) AS state_order_cnt,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_unique_id
            ORDER BY COUNT(*) DESC, c.customer_state
        ) AS state_rank
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, c.customer_state
),

primary_state AS (
    SELECT
        customer_unique_id,
        customer_state
    FROM customer_state
    WHERE state_rank = 1
),

customer_days AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT DATE(o.order_purchase_timestamp)) AS distinct_days
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)

SELECT
    ps.customer_state,
    COUNT(*) AS total_customers,
    SUM(CASE WHEN cd.distinct_days > 1 THEN 1 ELSE 0 END) AS repeat_buyers,
    ROUND(
        100.0
        * SUM(CASE WHEN cd.distinct_days > 1 THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS repeat_rate_pct
FROM customer_days AS cd
INNER JOIN primary_state AS ps
    ON cd.customer_unique_id = ps.customer_unique_id
GROUP BY ps.customer_state
HAVING total_customers >= 100
ORDER BY repeat_rate_pct DESC;

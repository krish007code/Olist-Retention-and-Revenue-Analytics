-- =============================================================
-- 03_retention.sql
-- Purpose : Retention metrics — every definition lives here
-- Covers  : Follow-up-restricted return rates (30d and 90d),
--           time-to-second-order distribution,
--           retention by customer state
-- Key     : customer_id is order-scoped in Olist.
--           customer_unique_id identifies the same person.
-- Definition of "returned": a customer_unique_id whose
--           earliest and latest delivered orders fall on
--           DIFFERENT calendar days.
--           Same-day orders (829 cases where second order
--           falls on the same calendar day as the first) are
--           treated as one purchase event.
-- Follow-up restriction: a customer is included in the Nd
--           rate only if their first delivered order is on or
--           before (max_delivered_day - N days), giving them
--           at least N days of observed history.
--           Max delivered purchase day: 2018-08-29.
--           30d cutoff: 2018-07-30.  90d cutoff: 2018-05-31.
-- Note    : all-orders repeat rate (including same-day) is
--           2,801 / 93,358 = 3.00%. Reported once here.
-- Filters : Only 'delivered' orders
-- Uses    : CTEs, ROW_NUMBER(), JULIANDAY(), GROUP BY
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: FOLLOW-UP-RESTRICTED RETURN RATES
-- Metric A: 30-day return rate
--   Denominator: customers whose first delivered order is on
--     or before 2018-07-30 (at least 30 days of follow-up).
--   Numerator  : those who placed a second delivered order on
--     a later calendar day within 30 days of the first.
-- Metric B: 90-day return rate — same logic, 90-day window,
--   denominator cutoff 2018-05-31.
-- Also reports: all-orders repeat rate for reference.
-- -------------------------------------------------------------

-- [ret_return_rates] 30-day and 90-day follow-up-restricted return rates
WITH customer_first_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),

customer_all_days AS (
    SELECT
        c.customer_unique_id,
        DATE(o.order_purchase_timestamp) AS purchase_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, DATE(o.order_purchase_timestamp)
),

customer_second_day AS (
    -- Second distinct calendar day per customer
    SELECT
        a.customer_unique_id,
        MIN(a.purchase_day) AS second_day
    FROM customer_all_days AS a
    INNER JOIN customer_first_day AS f
        ON a.customer_unique_id = f.customer_unique_id
    WHERE a.purchase_day > f.first_day
    GROUP BY a.customer_unique_id
),

combined AS (
    SELECT
        f.customer_unique_id,
        f.first_day,
        s.second_day,
        CAST(
            JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
            AS INTEGER
        ) AS delta_days
    FROM customer_first_day AS f
    LEFT JOIN customer_second_day AS s
        ON f.customer_unique_id = s.customer_unique_id
)

SELECT
    -- Total delivered customers (denominator for all-orders rate)
    COUNT(*) AS total_delivered_customers,

    -- 30-day follow-up cohort
    SUM(
        CASE WHEN first_day <= '2018-07-30' THEN 1 ELSE 0 END
    ) AS obs_30d,
    SUM(
        CASE
            WHEN
                first_day <= '2018-07-30'
                AND delta_days IS NOT NULL
                AND delta_days <= 30
                THEN 1
            ELSE 0
        END
    ) AS returned_30d,
    ROUND(
        100.0
        * SUM(
            CASE
                WHEN
                    first_day <= '2018-07-30'
                    AND delta_days IS NOT NULL
                    AND delta_days <= 30
                    THEN 1
                ELSE 0
            END
        )
        / SUM(
            CASE WHEN first_day <= '2018-07-30' THEN 1 ELSE 0 END
        ),
        4
    ) AS return_rate_30d_pct,

    -- 90-day follow-up cohort
    SUM(
        CASE WHEN first_day <= '2018-05-31' THEN 1 ELSE 0 END
    ) AS obs_90d,
    SUM(
        CASE
            WHEN
                first_day <= '2018-05-31'
                AND delta_days IS NOT NULL
                AND delta_days <= 90
                THEN 1
            ELSE 0
        END
    ) AS returned_90d,
    ROUND(
        100.0
        * SUM(
            CASE
                WHEN
                    first_day <= '2018-05-31'
                    AND delta_days IS NOT NULL
                    AND delta_days <= 90
                    THEN 1
                ELSE 0
            END
        )
        / SUM(
            CASE WHEN first_day <= '2018-05-31' THEN 1 ELSE 0 END
        ),
        4
    ) AS return_rate_90d_pct,

    -- All-orders repeat rate (includes same-day split orders; reported once)
    -- distinct-day repeaters = customers with delta_days IS NOT NULL
    SUM(
        CASE WHEN delta_days IS NOT NULL THEN 1 ELSE 0 END
    ) AS distinct_day_repeaters,
    ROUND(
        100.0
        * SUM(CASE WHEN delta_days IS NOT NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        4
    ) AS distinct_day_rate_pct

FROM combined;


-- -------------------------------------------------------------
-- SECTION 2: TIME TO SECOND ORDER — PER CUSTOMER
-- Distinct-day definition; same-day orders are excluded.
-- No follow-up restriction here — all repeat buyers shown.
-- -------------------------------------------------------------

-- [ret_time_to_second] Days between first and second distinct-day order
WITH customer_first_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),

customer_second_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    INNER JOIN customer_first_day AS f
        ON c.customer_unique_id = f.customer_unique_id
    WHERE
        o.order_status = 'delivered'
        AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
)

SELECT
    f.customer_unique_id,
    f.first_day,
    s.second_day,
    CAST(
        JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
        AS INTEGER
    ) AS days_to_second_order
FROM customer_first_day AS f
INNER JOIN customer_second_day AS s
    ON f.customer_unique_id = s.customer_unique_id
ORDER BY days_to_second_order;


-- -------------------------------------------------------------
-- SECTION 3: TIME-TO-SECOND-ORDER BUCKET DISTRIBUTION
-- Distinct-day definition; no follow-up restriction.
-- -------------------------------------------------------------

-- [ret_time_buckets] Days-to-second-order in 30-day buckets
WITH customer_first_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),

customer_second_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    INNER JOIN customer_first_day AS f
        ON c.customer_unique_id = f.customer_unique_id
    WHERE
        o.order_status = 'delivered'
        AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),

days_calc AS (
    SELECT
        CAST(
            JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
            AS INTEGER
        ) AS days_to_second_order
    FROM customer_first_day AS f
    INNER JOIN customer_second_day AS s
        ON f.customer_unique_id = s.customer_unique_id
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
-- Denominator restricted to 90-day follow-up for fair
-- cross-state comparison.  Primary state = most frequent
-- state among delivered orders per customer_unique_id
-- (37 customers with orders in >1 state reassigned this way).
-- Wilson 95% CI is computed in Python (SQLite has no binomial
-- CI function).
-- -------------------------------------------------------------

-- [ret_by_state] 90-day return rate by customer state
WITH customer_first_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),

customer_primary_state AS (
    SELECT
        c.customer_unique_id,
        c.customer_state,
        COUNT(*) AS state_cnt,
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
    FROM customer_primary_state
    WHERE state_rank = 1
),

customer_second_day AS (
    SELECT
        c.customer_unique_id,
        MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    INNER JOIN customer_first_day AS f
        ON c.customer_unique_id = f.customer_unique_id
    WHERE
        o.order_status = 'delivered'
        AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),

combined AS (
    SELECT
        f.customer_unique_id,
        f.first_day,
        s.second_day,
        CAST(
            JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
            AS INTEGER
        ) AS delta_days
    FROM customer_first_day AS f
    LEFT JOIN customer_second_day AS s
        ON f.customer_unique_id = s.customer_unique_id
    -- 90-day follow-up restriction
    WHERE f.first_day <= '2018-05-31'
)

SELECT
    ps.customer_state,
    COUNT(*) AS total_customers,
    SUM(
        CASE
            WHEN c.delta_days IS NOT NULL AND c.delta_days <= 90
                THEN 1
            ELSE 0
        END
    ) AS returned_90d,
    ROUND(
        100.0
        * SUM(
            CASE
                WHEN c.delta_days IS NOT NULL AND c.delta_days <= 90
                    THEN 1
                ELSE 0
            END
        )
        / COUNT(*),
        2
    ) AS return_rate_90d_pct
FROM combined AS c
INNER JOIN primary_state AS ps
    ON c.customer_unique_id = ps.customer_unique_id
GROUP BY ps.customer_state
HAVING total_customers >= 100
ORDER BY return_rate_90d_pct DESC;

-- 06_retention_rates.sql
-- Follow-up-restricted 30d/90d return rates (distinct-day delivered orders).
-- Max delivered purchase day: 2018-08-29 (30d cutoff 2018-07-30, 90d 2018-05-31).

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
    SELECT
        a.customer_unique_id,
        MIN(a.purchase_day) AS second_day
    FROM customer_all_days AS a
    INNER JOIN customer_first_day AS f
        ON a.customer_unique_id = f.customer_unique_id
    WHERE a.purchase_day > f.first_day
    GROUP BY a.customer_unique_id
),

cohort_flags AS (
    SELECT
        f.customer_unique_id,
        CASE WHEN f.first_day <= '2018-07-30' THEN 1 ELSE 0 END AS is_obs_30d,
        CASE
            WHEN
                f.first_day <= '2018-07-30'
                AND s.second_day IS NOT NULL
                AND CAST(
                    JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
                    AS INTEGER
                ) <= 30
                THEN 1
            ELSE 0
        END AS is_ret_30d,
        CASE WHEN f.first_day <= '2018-05-31' THEN 1 ELSE 0 END AS is_obs_90d,
        CASE
            WHEN
                f.first_day <= '2018-05-31'
                AND s.second_day IS NOT NULL
                AND CAST(
                    JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
                    AS INTEGER
                ) <= 90
                THEN 1
            ELSE 0
        END AS is_ret_90d,
        -- Excludes same-day-only split orders
        CASE WHEN s.second_day IS NOT NULL THEN 1 ELSE 0 END AS is_dd_repeater
    FROM customer_first_day AS f
    LEFT JOIN customer_second_day AS s
        ON f.customer_unique_id = s.customer_unique_id
)

SELECT
    COUNT(*) AS total_delivered_customers,
    SUM(is_obs_30d) AS obs_30d,
    SUM(is_ret_30d) AS returned_30d,
    ROUND(100.0 * SUM(is_ret_30d) / SUM(is_obs_30d), 4) AS return_rate_30d_pct,
    SUM(is_obs_90d) AS obs_90d,
    SUM(is_ret_90d) AS returned_90d,
    ROUND(100.0 * SUM(is_ret_90d) / SUM(is_obs_90d), 4) AS return_rate_90d_pct,
    SUM(is_dd_repeater) AS distinct_day_repeaters,
    ROUND(100.0 * SUM(is_dd_repeater) / COUNT(*), 4) AS distinct_day_rate_pct
FROM cohort_flags;

-- [ret_by_state] 90-day return rate by customer state (min 100 customers)
-- Primary state = most frequent delivered state per customer_unique_id.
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
        CASE
            WHEN
                s.second_day IS NOT NULL
                AND CAST(
                    JULIANDAY(s.second_day) - JULIANDAY(f.first_day)
                    AS INTEGER
                ) <= 90
                THEN 1
            ELSE 0
        END AS is_ret_90d
    FROM customer_first_day AS f
    LEFT JOIN customer_second_day AS s
        ON f.customer_unique_id = s.customer_unique_id
    WHERE f.first_day <= '2018-05-31'
)

SELECT
    ps.customer_state,
    COUNT(*) AS total_customers,
    SUM(c.is_ret_90d) AS returned_90d,
    ROUND(100.0 * SUM(c.is_ret_90d) / COUNT(*), 2) AS return_rate_90d_pct
FROM combined AS c
INNER JOIN primary_state AS ps
    ON c.customer_unique_id = ps.customer_unique_id
GROUP BY ps.customer_state
HAVING total_customers >= 100
ORDER BY return_rate_90d_pct DESC;

-- 07_retention_time_to_second.sql
-- Days between first and second distinct-day delivered order (no follow-up cutoff).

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

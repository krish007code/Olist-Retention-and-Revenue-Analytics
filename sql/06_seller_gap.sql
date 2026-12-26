-- =============================================================
-- 06_seller_gap.sql
-- Purpose : Seller supply vs customer demand gap by state
-- Covers  : Demand share, seller share, delivery outlier rate,
--           sellers per 1000 orders per state
-- Used by : Recommendation 2 (geographic expansion)
-- Note    : seller_state column exists in the sellers table.
--           The claim "we have customer state but not seller
--           state" in earlier versions was incorrect.
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- [seller_gap] Demand share vs seller share vs late-delivery rate by state
WITH state_demand AS (
    SELECT
        c.customer_state AS cust_state,
        COUNT(DISTINCT o.order_id) AS demand_orders,
        ROUND(SUM(op.payment_value), 2) AS demand_revenue
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    INNER JOIN order_payments AS op
        ON o.order_id = op.order_id
    WHERE
        o.order_status = 'delivered'
        AND op.payment_value > 0
    GROUP BY c.customer_state
),

state_sellers AS (
    SELECT
        seller_state AS sell_state,
        COUNT(DISTINCT seller_id) AS seller_cnt
    FROM sellers
    GROUP BY seller_state
),

state_late AS (
    SELECT
        c.customer_state AS late_state,
        COUNT(*) AS total_delivered,
        SUM(
            CASE
                WHEN CAST(
                    JULIANDAY(o.order_delivered_customer_date)
                    - JULIANDAY(o.order_estimated_delivery_date)
                    AS INTEGER
                ) > 0 THEN 1
                ELSE 0
            END
        ) AS late_cnt
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    WHERE
        o.order_status = 'delivered'
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_estimated_delivery_date IS NOT NULL
    GROUP BY c.customer_state
),

revenue_total AS (
    SELECT ROUND(SUM(demand_revenue), 2) AS total_rev
    FROM state_demand
),

seller_total AS (
    SELECT SUM(seller_cnt) AS total_sellers
    FROM state_sellers
)

SELECT
    sd.cust_state,
    sd.demand_orders,
    ROUND(100.0 * sd.demand_revenue / rt.total_rev, 2) AS demand_share_pct,
    COALESCE(ss.seller_cnt, 0) AS seller_cnt,
    ROUND(
        100.0 * COALESCE(ss.seller_cnt, 0) / st2.total_sellers,
        2
    ) AS seller_share_pct,
    ROUND(
        100.0 * COALESCE(ss.seller_cnt, 0) / st2.total_sellers
        - 100.0 * sd.demand_revenue / rt.total_rev,
        2
    ) AS seller_minus_demand_pct,
    ROUND(
        1000.0 * COALESCE(ss.seller_cnt, 0) / sd.demand_orders,
        1
    ) AS sellers_per_1000_orders,
    ROUND(
        100.0 * COALESCE(sl.late_cnt, 0) / COALESCE(sl.total_delivered, 1),
        2
    ) AS late_delivery_rate_pct
FROM state_demand AS sd
LEFT JOIN state_sellers AS ss
    ON sd.cust_state = ss.sell_state
LEFT JOIN state_late AS sl
    ON sd.cust_state = sl.late_state
CROSS JOIN revenue_total AS rt
CROSS JOIN seller_total AS st2
ORDER BY demand_share_pct DESC;

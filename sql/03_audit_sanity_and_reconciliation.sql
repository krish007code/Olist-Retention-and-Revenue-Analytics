-- 03_audit_sanity_and_reconciliation.sql
-- Order status, value sanity checks, payment/item reconciliation, and customer IDs.

-- [7a] Order status distribution
SELECT
    order_status,
    COUNT(*) AS order_cnt,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM orders
GROUP BY order_status
ORDER BY order_cnt DESC;

-- [7b] Delivered orders with no actual delivery date
SELECT
    'delivered orders missing delivery date' AS chk,
    COUNT(*) AS issue_cnt
FROM orders
WHERE
    order_status = 'delivered'
    AND order_delivered_customer_date IS NULL;

-- [7c] Orders where delivery date is before purchase date
SELECT
    'delivery before purchase date' AS chk,
    COUNT(*) AS issue_cnt
FROM orders
WHERE
    order_delivered_customer_date IS NOT NULL
    AND order_purchase_timestamp IS NOT NULL
    AND order_delivered_customer_date < order_purchase_timestamp;

-- [7d] Payment value <= 0
SELECT
    'payments with value <= 0' AS chk,
    COUNT(*) AS issue_cnt
FROM order_payments
WHERE payment_value <= 0;

-- [7e] Item price <= 0
SELECT
    'order_items with price <= 0' AS chk,
    COUNT(*) AS issue_cnt
FROM order_items
WHERE price <= 0;

-- [7f] Date range of orders (Sep 2016 - Oct 2018)
SELECT
    MIN(order_purchase_timestamp) AS earliest_order,
    MAX(order_purchase_timestamp) AS latest_order,
    COUNT(
        DISTINCT STRFTIME('%Y-%m', order_purchase_timestamp)
    ) AS active_months
FROM orders
WHERE order_purchase_timestamp IS NOT NULL;

-- [8a] Per-order gap: payment total vs item total (price + freight)
WITH item_totals AS (
    SELECT
        order_id,
        ROUND(SUM(price + freight_value), 2) AS item_total
    FROM order_items
    GROUP BY order_id
),

payment_totals AS (
    SELECT
        order_id,
        ROUND(SUM(payment_value), 2) AS payment_total
    FROM order_payments
    GROUP BY order_id
),

reconciled AS (
    SELECT
        it.order_id,
        it.item_total,
        pt.payment_total,
        ROUND(pt.payment_total - it.item_total, 2) AS gap
    FROM item_totals AS it
    LEFT JOIN payment_totals AS pt
        ON it.order_id = pt.order_id
)

SELECT
    COUNT(*) AS orders_with_gap,
    ROUND(AVG(ABS(gap)), 2) AS avg_abs_gap_brl,
    ROUND(MAX(ABS(gap)), 2) AS max_abs_gap_brl,
    SUM(CASE WHEN ABS(gap) > 1.0 THEN 1 ELSE 0 END) AS orders_gap_gt_1_brl,
    SUM(CASE WHEN payment_total IS NULL THEN 1 ELSE 0 END) AS orders_no_payment
FROM reconciled;

-- [9a] customer_id vs customer_unique_id cardinality
SELECT
    COUNT(*) AS total_customer_rows,
    COUNT(DISTINCT customer_id) AS distinct_customer_ids,
    COUNT(DISTINCT customer_unique_id) AS distinct_unique_customers,
    COUNT(*) - COUNT(DISTINCT customer_unique_id) AS extra_rows_from_repeats
FROM customers;

-- [9b] Distribution of orders per unique customer (all statuses)
WITH orders_per_customer AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS order_cnt
    FROM orders AS o
    INNER JOIN customers AS c
        ON o.customer_id = c.customer_id
    GROUP BY c.customer_unique_id
)

SELECT
    order_cnt,
    COUNT(*) AS customer_cnt,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
        2
    ) AS pct_of_customers
FROM orders_per_customer
GROUP BY order_cnt
ORDER BY order_cnt;

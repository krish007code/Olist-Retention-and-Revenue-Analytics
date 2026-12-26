-- =============================================================
-- 01_audit.sql
-- Purpose : Loading checks and data quality audit
-- Covers  : Row counts, null rates, duplicate keys,
--           broken foreign keys, value-level sanity checks,
--           payment vs item price reconciliation
-- Rule    : No business metric is defined here.
--           This file only answers: "is the data safe to use?"
-- Dialect : ANSI SQL (SQLite)
-- =============================================================


-- -------------------------------------------------------------
-- SECTION 1: ROW COUNTS
-- Baseline check — confirms every table loaded correctly.
-- -------------------------------------------------------------

-- [1a] Row count per table
SELECT
    'customers' AS tbl,
    COUNT(*) AS row_cnt
FROM customers
UNION ALL
SELECT
    'orders' AS tbl,
    COUNT(*) AS row_cnt
FROM orders
UNION ALL
SELECT
    'order_items' AS tbl,
    COUNT(*) AS row_cnt
FROM order_items
UNION ALL
SELECT
    'order_payments' AS tbl,
    COUNT(*) AS row_cnt
FROM order_payments
UNION ALL
SELECT
    'order_reviews' AS tbl,
    COUNT(*) AS row_cnt
FROM order_reviews
UNION ALL
SELECT
    'products' AS tbl,
    COUNT(*) AS row_cnt
FROM products
UNION ALL
SELECT
    'sellers' AS tbl,
    COUNT(*) AS row_cnt
FROM sellers
UNION ALL
SELECT
    'geolocation' AS tbl,
    COUNT(*) AS row_cnt
FROM geolocation
UNION ALL
SELECT
    'category_translation' AS tbl,
    COUNT(*) AS row_cnt
FROM category_translation;


-- -------------------------------------------------------------
-- SECTION 2: NULL AUDIT — ORDERS TABLE
-- Every column that matters for revenue, retention, and cohort
-- analysis must have its null rate understood before use.
-- -------------------------------------------------------------

-- [2a] Null counts on orders columns
SELECT
    'order_id' AS col,
    SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS null_pct
FROM orders
UNION ALL
SELECT
    'customer_id' AS col,
    SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS null_pct
FROM orders
UNION ALL
SELECT
    'order_status' AS col,
    SUM(CASE WHEN order_status IS NULL THEN 1 ELSE 0 END) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(CASE WHEN order_status IS NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS null_pct
FROM orders
UNION ALL
SELECT
    'order_purchase_timestamp' AS col,
    SUM(
        CASE WHEN order_purchase_timestamp IS NULL THEN 1 ELSE 0 END
    ) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(
            CASE WHEN order_purchase_timestamp IS NULL THEN 1 ELSE 0 END
        )
        / COUNT(*),
        2
    ) AS null_pct
FROM orders
UNION ALL
SELECT
    'order_delivered_customer_date' AS col,
    SUM(
        CASE
            WHEN order_delivered_customer_date IS NULL THEN 1 ELSE 0
        END
    ) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(
            CASE
                WHEN order_delivered_customer_date IS NULL THEN 1 ELSE 0
            END
        )
        / COUNT(*),
        2
    ) AS null_pct
FROM orders
UNION ALL
SELECT
    'order_estimated_delivery_date' AS col,
    SUM(
        CASE
            WHEN order_estimated_delivery_date IS NULL THEN 1 ELSE 0
        END
    ) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(
            CASE
                WHEN order_estimated_delivery_date IS NULL THEN 1 ELSE 0
            END
        )
        / COUNT(*),
        2
    ) AS null_pct
FROM orders;


-- -------------------------------------------------------------
-- SECTION 3: NULL AUDIT — ORDER_PAYMENTS TABLE
-- payment_value drives every revenue metric.
-- -------------------------------------------------------------

-- [3a] Null counts on order_payments columns
SELECT
    'order_id' AS col,
    SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS null_pct
FROM order_payments
UNION ALL
SELECT
    'payment_value' AS col,
    SUM(CASE WHEN payment_value IS NULL THEN 1 ELSE 0 END) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(CASE WHEN payment_value IS NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS null_pct
FROM order_payments
UNION ALL
SELECT
    'payment_type' AS col,
    SUM(CASE WHEN payment_type IS NULL THEN 1 ELSE 0 END) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(CASE WHEN payment_type IS NULL THEN 1 ELSE 0 END)
        / COUNT(*),
        2
    ) AS null_pct
FROM order_payments;


-- -------------------------------------------------------------
-- SECTION 4: NULL AUDIT — PRODUCTS TABLE
-- product_category_name feeds the revenue-by-category metric.
-- -------------------------------------------------------------

-- [4a] Null count on product_category_name
SELECT
    'product_category_name' AS col,
    SUM(
        CASE WHEN product_category_name IS NULL THEN 1 ELSE 0 END
    ) AS null_cnt,
    COUNT(*) AS total_rows,
    ROUND(
        100.0
        * SUM(
            CASE WHEN product_category_name IS NULL THEN 1 ELSE 0 END
        )
        / COUNT(*),
        2
    ) AS null_pct
FROM products;


-- -------------------------------------------------------------
-- SECTION 5: DUPLICATE KEY CHECKS
-- Duplicate primary keys corrupt joins and inflate counts.
-- -------------------------------------------------------------

-- [5a] Duplicate order_id in orders (should be 0)
SELECT
    'orders.order_id duplicates' AS chk,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_cnt
FROM orders;

-- [5b] Duplicate customer_id in customers (should be 0)
SELECT
    'customers.customer_id duplicates' AS chk,
    COUNT(*) - COUNT(DISTINCT customer_id) AS duplicate_cnt
FROM customers;

-- [5c] Duplicate product_id in products (should be 0)
SELECT
    'products.product_id duplicates' AS chk,
    COUNT(*) - COUNT(DISTINCT product_id) AS duplicate_cnt
FROM products;

-- [5d] Duplicate seller_id in sellers (should be 0)
SELECT
    'sellers.seller_id duplicates' AS chk,
    COUNT(*) - COUNT(DISTINCT seller_id) AS duplicate_cnt
FROM sellers;

-- [5e] Duplicate review_id in order_reviews (should be 0)
SELECT
    'order_reviews.review_id duplicates' AS chk,
    COUNT(*) - COUNT(DISTINCT review_id) AS duplicate_cnt
FROM order_reviews;

-- [5f] Orders with more than one review row
-- 547 orders have >1 review; the delivery-review analysis
-- deduplicates by taking AVG(review_score) per order_id.
SELECT
    'orders with more than one review row' AS chk,
    COUNT(*) AS order_cnt
FROM (
    SELECT order_id
    FROM order_reviews
    GROUP BY order_id
    HAVING COUNT(*) > 1
) AS multi_review_orders;


-- -------------------------------------------------------------
-- SECTION 6: BROKEN FOREIGN KEY CHECKS
-- Orphaned rows break joins silently and cause undercounts.
-- -------------------------------------------------------------

-- [6a] Orders with no matching customer
SELECT
    'orders with no matching customer' AS chk,
    COUNT(*) AS orphan_cnt
FROM orders AS o
LEFT JOIN customers AS c
    ON o.customer_id = c.customer_id
WHERE c.customer_id IS NULL;

-- [6b] Order items with no matching order
SELECT
    'order_items with no matching order' AS chk,
    COUNT(*) AS orphan_cnt
FROM order_items AS oi
LEFT JOIN orders AS o
    ON oi.order_id = o.order_id
WHERE o.order_id IS NULL;

-- [6c] Order payments with no matching order
SELECT
    'order_payments with no matching order' AS chk,
    COUNT(*) AS orphan_cnt
FROM order_payments AS op
LEFT JOIN orders AS o
    ON op.order_id = o.order_id
WHERE o.order_id IS NULL;

-- [6d] Order reviews with no matching order
SELECT
    'order_reviews with no matching order' AS chk,
    COUNT(*) AS orphan_cnt
FROM order_reviews AS orv
LEFT JOIN orders AS o
    ON orv.order_id = o.order_id
WHERE o.order_id IS NULL;

-- [6e] Order items with no matching product
SELECT
    'order_items with no matching product' AS chk,
    COUNT(*) AS orphan_cnt
FROM order_items AS oi
LEFT JOIN products AS p
    ON oi.product_id = p.product_id
WHERE p.product_id IS NULL;

-- [6f] Order items with no matching seller
SELECT
    'order_items with no matching seller' AS chk,
    COUNT(*) AS orphan_cnt
FROM order_items AS oi
LEFT JOIN sellers AS s
    ON oi.seller_id = s.seller_id
WHERE s.seller_id IS NULL;

-- [6g] Orders in order_items but missing from order_payments
-- These orders have items but no recorded payment — cannot be used
-- in revenue calculations.
SELECT
    'orders with items but no payment' AS chk,
    COUNT(DISTINCT oi.order_id) AS orphan_cnt
FROM order_items AS oi
LEFT JOIN order_payments AS op
    ON oi.order_id = op.order_id
WHERE op.order_id IS NULL;


-- -------------------------------------------------------------
-- SECTION 7: VALUE-LEVEL SANITY CHECKS
-- Catches impossible or suspicious values that pass null checks.
-- -------------------------------------------------------------

-- [7a] Order status distribution
-- Shows all statuses so we know which to include in revenue
-- (only "delivered" is reliable for completed revenue).
SELECT
    order_status,
    COUNT(*) AS order_cnt,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM orders
GROUP BY order_status
ORDER BY order_cnt DESC;

-- [7b] Delivered orders with no actual delivery date
-- These cannot be used in delivery-time or retention calculations.
SELECT
    'delivered orders missing delivery date' AS chk,
    COUNT(*) AS issue_cnt
FROM orders
WHERE
    order_status = 'delivered'
    AND order_delivered_customer_date IS NULL;

-- [7c] Orders where delivery date is before purchase date
-- Impossible — indicates timestamp data corruption.
SELECT
    'delivery before purchase date' AS chk,
    COUNT(*) AS issue_cnt
FROM orders
WHERE
    order_delivered_customer_date IS NOT NULL
    AND order_purchase_timestamp IS NOT NULL
    AND order_delivered_customer_date < order_purchase_timestamp;

-- [7d] Payment value <= 0
-- Zero or negative payments are not valid revenue rows.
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

-- [7f] Date range of orders
-- Confirms the dataset covers the expected window (Sep 2016 – Oct 2018).
SELECT
    MIN(order_purchase_timestamp) AS earliest_order,
    MAX(order_purchase_timestamp) AS latest_order,
    COUNT(
        DISTINCT STRFTIME('%Y-%m', order_purchase_timestamp)
    ) AS active_months
FROM orders
WHERE order_purchase_timestamp IS NOT NULL;


-- -------------------------------------------------------------
-- SECTION 8: PAYMENT vs ITEM PRICE RECONCILIATION
-- payment_value (order_payments) should be >= sum of item
-- prices + freight (order_items).  Large gaps indicate
-- missing payment rows or data entry errors.
-- -------------------------------------------------------------

-- [8a] Per-order gap: payment total vs item total
-- Shows orders where the two sources disagree by more than R$1
-- (small rounding differences are acceptable).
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


-- -------------------------------------------------------------
-- SECTION 9: CUSTOMER UNIQUENESS CHECK
-- customer_id is order-scoped in Olist; customer_unique_id
-- tracks the same person across orders.  This check confirms
-- the distinction and flags how many true repeat buyers exist.
-- -------------------------------------------------------------

-- [9a] customer_id vs customer_unique_id cardinality
SELECT
    COUNT(*) AS total_customer_rows,
    COUNT(DISTINCT customer_id) AS distinct_customer_ids,
    COUNT(DISTINCT customer_unique_id) AS distinct_unique_customers,
    COUNT(*) - COUNT(DISTINCT customer_unique_id) AS extra_rows_from_repeats
FROM customers;

-- [9b] Distribution of orders per unique customer
-- If 97%+ have only 1 order, cohort analysis will show near-zero
-- retention — which is a real finding, not a data error.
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

-- 02_audit_keys_and_joins.sql
-- Duplicate primary key checks, multi-review orders, and broken foreign keys.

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

-- [5e] Duplicate review_id in order_reviews (expected 0; flags known duplicates)
SELECT
    'order_reviews.review_id duplicates' AS chk,
    COUNT(*) - COUNT(DISTINCT review_id) AS duplicate_cnt
FROM order_reviews;

-- [5f] Orders with more than one review row
SELECT
    'orders with more than one review row' AS chk,
    COUNT(*) AS order_cnt
FROM (
    SELECT order_id
    FROM order_reviews
    GROUP BY order_id
    HAVING COUNT(*) > 1
) AS multi_review_orders;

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
SELECT
    'orders with items but no payment' AS chk,
    COUNT(DISTINCT oi.order_id) AS orphan_cnt
FROM order_items AS oi
LEFT JOIN order_payments AS op
    ON oi.order_id = op.order_id
WHERE op.order_id IS NULL;

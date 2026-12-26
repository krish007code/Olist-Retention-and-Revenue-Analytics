-- 01_audit_counts_and_nulls.sql
-- Row counts and null-rate checks for key columns.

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

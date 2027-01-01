"""
dashboard/app.py
----------------
Streamlit interactive BI dashboard for the Olist Retention & Revenue Analytics
project.  Reads directly from the SQLite database at the project root (olist.db).

Run locally:
    streamlit run dashboard/app.py

Deploy to Streamlit Community Cloud:
    Push this repo to GitHub and connect at https://share.streamlit.io/
    Set the main file path to: dashboard/app.py
    The app auto-builds olist.db from the committed CSVs on first run.
"""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

# ---------------------------------------------------------------------------
# Page config — must be the very first Streamlit call
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Olist BI Dashboard",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Database path resolution
# Works whether the app is run from the project root or from dashboard/
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_PROJECT_ROOT = _HERE.parent
DB_PATH = _PROJECT_ROOT / "olist.db"
DATA_DIR = _PROJECT_ROOT / "data" / "archive"

# ---------------------------------------------------------------------------
# Bootstrap: build olist.db from CSVs if it doesn't exist
# (Streamlit Cloud doesn't persist the DB between deploys, so we rebuild it
#  on first run from the CSVs that are committed to the repo.)
# ---------------------------------------------------------------------------
CSV_TABLE_MAP: dict[str, str] = {
    "olist_customers_dataset": "customers",
    "olist_order_items_dataset": "order_items",
    "olist_order_payments_dataset": "order_payments",
    "olist_order_reviews_dataset": "order_reviews",
    "olist_orders_dataset": "orders",
    "olist_products_dataset": "products",
    "olist_sellers_dataset": "sellers",
    "product_category_name_translation": "category_translation",
    # olist_geolocation_dataset excluded — 59 MB, not used by any dashboard query
}


# ---------------------------------------------------------------------------
# Shared DB helper  (defined before bootstrap so bootstrap can clear its cache)
# ---------------------------------------------------------------------------
@st.cache_resource
def get_connection() -> sqlite3.Connection:
    """Return a cached, read-only SQLite connection."""
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    return conn


@st.cache_data(ttl=3600)
def query(_sql: str) -> pd.DataFrame:
    """Execute a SQL string and return a DataFrame (cached for 1 hour)."""
    conn = get_connection()
    return pd.read_sql(_sql, conn)


# ---------------------------------------------------------------------------
# Bootstrap: build olist.db from CSVs if it doesn't exist
# (Streamlit Cloud doesn't persist the DB between deploys — rebuilt on first
#  run from the CSVs committed to the repo.)
# ---------------------------------------------------------------------------
def _bootstrap_db() -> None:
    """Build olist.db from CSVs if it is missing or empty."""
    if DB_PATH.exists() and DB_PATH.stat().st_size > 1_000_000:
        return  # already built

    missing = [
        stem for stem in CSV_TABLE_MAP
        if not (DATA_DIR / f"{stem}.csv").exists()
    ]
    if missing:
        st.error(
            "olist.db not found and the following CSV files are missing from "
            f"`data/archive/`: {missing}.  "
            "Download the dataset from "
            "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce "
            "and place the CSVs in `data/archive/`."
        )
        st.stop()

    with st.spinner("Building database from CSVs — this takes about 30 seconds on first run…"):
        db_conn = sqlite3.connect(str(DB_PATH))
        for stem, table in CSV_TABLE_MAP.items():
            csv_path = DATA_DIR / f"{stem}.csv"
            df = pd.read_csv(csv_path, low_memory=False)
            df.columns = [c.strip().lower().lstrip("\ufeff") for c in df.columns]
            df.to_sql(table, db_conn, if_exists="replace", index=False)
        db_conn.close()
    # Clear the cached connection so next query opens the freshly built DB
    get_connection.clear()
    st.rerun()


_bootstrap_db()


# ---------------------------------------------------------------------------
# SQL strings (inline — mirrors the named blocks in sql/ files)
# ---------------------------------------------------------------------------

SQL_MONTHLY_REVENUE = """
WITH delivered_payments AS (
    SELECT
        op.order_id,
        op.payment_value,
        STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM order_payments AS op
    INNER JOIN orders AS o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
)
SELECT
    order_month,
    ROUND(SUM(payment_value), 2) AS monthly_revenue,
    COUNT(DISTINCT order_id) AS order_cnt
FROM delivered_payments
GROUP BY order_month
ORDER BY order_month
"""

SQL_OVERALL_AOV = """
WITH order_totals AS (
    SELECT op.order_id, SUM(op.payment_value) AS order_value
    FROM order_payments AS op
    INNER JOIN orders AS o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id
)
SELECT
    ROUND(SUM(order_value), 2) AS total_revenue,
    COUNT(order_id)            AS total_orders,
    ROUND(SUM(order_value) / COUNT(order_id), 2) AS overall_aov
FROM order_totals
"""

SQL_MONTHLY_AOV = """
WITH order_totals AS (
    SELECT
        op.order_id,
        SUM(op.payment_value) AS order_value,
        STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM order_payments AS op
    INNER JOIN orders AS o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id, order_month
)
SELECT
    order_month,
    ROUND(AVG(order_value), 2) AS avg_order_value,
    COUNT(order_id) AS order_cnt
FROM order_totals
GROUP BY order_month
ORDER BY order_month
"""

SQL_CATEGORY_REVENUE = """
WITH order_totals AS (
    SELECT op.order_id, ROUND(SUM(op.payment_value), 2) AS order_total
    FROM order_payments AS op
    INNER JOIN orders AS o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id
),
item_totals AS (
    SELECT
        oi.order_id, oi.product_id,
        oi.price + oi.freight_value AS item_value,
        SUM(oi.price + oi.freight_value) OVER (PARTITION BY oi.order_id) AS order_item_total
    FROM order_items AS oi
    INNER JOIN order_totals AS ot ON oi.order_id = ot.order_id
),
item_allocated AS (
    SELECT
        it.order_id,
        COALESCE(ct.product_category_name_english, 'uncategorised') AS category_en,
        ot.order_total * (it.item_value / it.order_item_total) AS alloc_rev
    FROM item_totals AS it
    INNER JOIN order_totals AS ot ON it.order_id = ot.order_id
    LEFT JOIN products AS p ON it.product_id = p.product_id
    LEFT JOIN category_translation AS ct ON p.product_category_name = ct.product_category_name
),
category_revenue AS (
    SELECT
        category_en,
        ROUND(SUM(alloc_rev), 2) AS total_revenue,
        COUNT(DISTINCT order_id) AS order_cnt
    FROM item_allocated
    GROUP BY category_en
)
SELECT
    category_en,
    total_revenue,
    order_cnt,
    ROUND(100.0 * total_revenue / SUM(total_revenue) OVER (), 2) AS revenue_share_pct,
    RANK() OVER (ORDER BY total_revenue DESC) AS revenue_rank
FROM category_revenue
ORDER BY total_revenue DESC
LIMIT 20
"""

SQL_STATE_REVENUE = """
WITH order_state AS (
    SELECT
        o.order_id,
        c.customer_state,
        SUM(op.payment_value) AS order_value
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    INNER JOIN order_payments AS op ON o.order_id = op.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY o.order_id, c.customer_state
)
SELECT
    customer_state,
    ROUND(SUM(order_value), 2) AS total_revenue,
    COUNT(DISTINCT order_id) AS order_cnt,
    ROUND(AVG(order_value), 2) AS avg_order_value,
    ROUND(100.0 * SUM(order_value) / SUM(SUM(order_value)) OVER (), 2) AS revenue_share_pct
FROM order_state
GROUP BY customer_state
ORDER BY total_revenue DESC
"""

SQL_RETURN_RATES = """
WITH customer_first_day AS (
    SELECT c.customer_unique_id, MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
customer_all_days AS (
    SELECT c.customer_unique_id, DATE(o.order_purchase_timestamp) AS purchase_day
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, DATE(o.order_purchase_timestamp)
),
customer_second_day AS (
    SELECT a.customer_unique_id, MIN(a.purchase_day) AS second_day
    FROM customer_all_days AS a
    INNER JOIN customer_first_day AS f ON a.customer_unique_id = f.customer_unique_id
    WHERE a.purchase_day > f.first_day
    GROUP BY a.customer_unique_id
),
cohort_flags AS (
    SELECT
        f.customer_unique_id,
        CASE WHEN f.first_day <= '2018-07-30' THEN 1 ELSE 0 END AS is_obs_30d,
        CASE WHEN f.first_day <= '2018-07-30'
                  AND s.second_day IS NOT NULL
                  AND CAST(JULIANDAY(s.second_day) - JULIANDAY(f.first_day) AS INTEGER) <= 30
             THEN 1 ELSE 0 END AS is_ret_30d,
        CASE WHEN f.first_day <= '2018-05-31' THEN 1 ELSE 0 END AS is_obs_90d,
        CASE WHEN f.first_day <= '2018-05-31'
                  AND s.second_day IS NOT NULL
                  AND CAST(JULIANDAY(s.second_day) - JULIANDAY(f.first_day) AS INTEGER) <= 90
             THEN 1 ELSE 0 END AS is_ret_90d,
        CASE WHEN s.second_day IS NOT NULL THEN 1 ELSE 0 END AS is_dd_repeater
    FROM customer_first_day AS f
    LEFT JOIN customer_second_day AS s ON f.customer_unique_id = s.customer_unique_id
)
SELECT
    COUNT(*) AS total_delivered_customers,
    SUM(is_obs_30d) AS obs_30d, SUM(is_ret_30d) AS returned_30d,
    ROUND(100.0 * SUM(is_ret_30d) / SUM(is_obs_30d), 4) AS return_rate_30d_pct,
    SUM(is_obs_90d) AS obs_90d, SUM(is_ret_90d) AS returned_90d,
    ROUND(100.0 * SUM(is_ret_90d) / SUM(is_obs_90d), 4) AS return_rate_90d_pct,
    SUM(is_dd_repeater) AS distinct_day_repeaters,
    ROUND(100.0 * SUM(is_dd_repeater) / COUNT(*), 4) AS distinct_day_rate_pct
FROM cohort_flags
"""

SQL_RETENTION_BY_STATE = """
WITH customer_first_day AS (
    SELECT c.customer_unique_id, MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
customer_primary_state AS (
    SELECT
        c.customer_unique_id, c.customer_state, COUNT(*) AS state_cnt,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_unique_id
            ORDER BY COUNT(*) DESC, c.customer_state
        ) AS state_rank
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, c.customer_state
),
primary_state AS (
    SELECT customer_unique_id, customer_state
    FROM customer_primary_state WHERE state_rank = 1
),
customer_second_day AS (
    SELECT c.customer_unique_id, MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    INNER JOIN customer_first_day AS f ON c.customer_unique_id = f.customer_unique_id
    WHERE o.order_status = 'delivered' AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),
combined AS (
    SELECT
        f.customer_unique_id,
        CASE WHEN s.second_day IS NOT NULL
                  AND CAST(JULIANDAY(s.second_day) - JULIANDAY(f.first_day) AS INTEGER) <= 90
             THEN 1 ELSE 0 END AS is_ret_90d
    FROM customer_first_day AS f
    LEFT JOIN customer_second_day AS s ON f.customer_unique_id = s.customer_unique_id
    WHERE f.first_day <= '2018-05-31'
)
SELECT
    ps.customer_state,
    COUNT(*) AS total_customers,
    SUM(c.is_ret_90d) AS returned_90d,
    ROUND(100.0 * SUM(c.is_ret_90d) / COUNT(*), 2) AS return_rate_90d_pct
FROM combined AS c
INNER JOIN primary_state AS ps ON c.customer_unique_id = ps.customer_unique_id
GROUP BY ps.customer_state
HAVING total_customers >= 100
ORDER BY return_rate_90d_pct DESC
"""

SQL_TIME_BUCKETS = """
WITH customer_first_day AS (
    SELECT c.customer_unique_id, MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
customer_second_day AS (
    SELECT c.customer_unique_id, MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    INNER JOIN customer_first_day AS f ON c.customer_unique_id = f.customer_unique_id
    WHERE o.order_status = 'delivered' AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),
days_calc AS (
    SELECT CAST(JULIANDAY(s.second_day) - JULIANDAY(f.first_day) AS INTEGER) AS days_to_second_order
    FROM customer_first_day AS f
    INNER JOIN customer_second_day AS s ON f.customer_unique_id = s.customer_unique_id
),
bucketed AS (
    SELECT
        days_to_second_order,
        CASE
            WHEN days_to_second_order <= 30 THEN '0–30 days'
            WHEN days_to_second_order <= 60 THEN '31–60 days'
            WHEN days_to_second_order <= 90 THEN '61–90 days'
            WHEN days_to_second_order <= 180 THEN '91–180 days'
            WHEN days_to_second_order <= 365 THEN '181–365 days'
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
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_repeats
FROM bucketed
GROUP BY day_bucket, bucket_order
ORDER BY bucket_order
"""

SQL_COHORT_RETENTION = """
WITH first_orders AS (
    SELECT
        c.customer_unique_id,
        STRFTIME('%Y-%m', MIN(o.order_purchase_timestamp)) AS cohort_month
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
cohort_sizes AS (
    SELECT cohort_month, COUNT(DISTINCT customer_unique_id) AS cohort_size,
           CASE WHEN COUNT(DISTINCT customer_unique_id) < 50 THEN 1 ELSE 0 END AS tiny_cohort_flag
    FROM first_orders GROUP BY cohort_month
),
all_orders AS (
    SELECT c.customer_unique_id, STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM orders AS o
    INNER JOIN customers AS c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, order_month
),
cohort_joined AS (
    SELECT
        fo.customer_unique_id, fo.cohort_month,
        (
            (CAST(SUBSTR(ao.order_month, 1, 4) AS INTEGER)
             - CAST(SUBSTR(fo.cohort_month, 1, 4) AS INTEGER)) * 12
            + CAST(SUBSTR(ao.order_month, 6, 2) AS INTEGER)
            - CAST(SUBSTR(fo.cohort_month, 6, 2) AS INTEGER)
        ) AS month_age
    FROM first_orders AS fo
    INNER JOIN all_orders AS ao ON fo.customer_unique_id = ao.customer_unique_id
),
activity AS (
    SELECT cohort_month, month_age, COUNT(DISTINCT customer_unique_id) AS active_customers
    FROM cohort_joined WHERE month_age <= 12
    GROUP BY cohort_month, month_age
)
SELECT
    a.cohort_month, a.month_age, a.active_customers,
    cs.cohort_size, cs.tiny_cohort_flag,
    ROUND(100.0 * a.active_customers / cs.cohort_size, 2) AS retention_pct
FROM activity AS a
INNER JOIN cohort_sizes AS cs ON a.cohort_month = cs.cohort_month
ORDER BY a.cohort_month, a.month_age
"""

SQL_DAILY_REVENUE = """
WITH analysis_window AS (
    SELECT
        DATE(o.order_purchase_timestamp) AS order_day,
        ROUND(SUM(op.payment_value), 2) AS daily_revenue,
        COUNT(DISTINCT o.order_id) AS order_cnt
    FROM orders AS o
    INNER JOIN order_payments AS op ON o.order_id = op.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
      AND DATE(o.order_purchase_timestamp) >= '2017-01-05'
    GROUP BY DATE(o.order_purchase_timestamp)
),
global_stats AS (
    SELECT
        AVG(daily_revenue) AS mean_rev,
        SQRT(AVG(daily_revenue * daily_revenue) - AVG(daily_revenue) * AVG(daily_revenue))
            AS stddev_rev
    FROM analysis_window
),
scored AS (
    SELECT
        aw.order_day, aw.daily_revenue, aw.order_cnt,
        gs.mean_rev, gs.stddev_rev,
        ROUND((aw.daily_revenue - gs.mean_rev) / gs.stddev_rev, 2) AS z_score
    FROM analysis_window AS aw CROSS JOIN global_stats AS gs
)
SELECT
    order_day, daily_revenue, order_cnt, z_score,
    ROUND(mean_rev, 2) AS mean_daily_rev,
    ROUND(stddev_rev, 2) AS stddev_daily_rev,
    CASE WHEN z_score > 2.0 THEN 1 ELSE 0 END AS is_anomaly,
    CASE
        WHEN order_day = '2017-11-24' THEN 'Black Friday 2017'
        WHEN z_score > 2.0 AND STRFTIME('%m-%d', order_day) = '11-25'
             THEN 'Sat after Black Friday 2017'
        WHEN z_score > 2.0 AND STRFTIME('%m', order_day) = '11'
             THEN 'November seasonal period'
        WHEN z_score > 2.0 THEN 'Unexplained spike'
        ELSE 'Normal'
    END AS likely_cause
FROM scored ORDER BY order_day
"""

SQL_PAYMENT_OUTLIERS = """
WITH order_totals AS (
    SELECT op.order_id, ROUND(SUM(op.payment_value), 2) AS order_total
    FROM order_payments AS op
    INNER JOIN orders AS o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id
),
global_stats AS (
    SELECT
        AVG(order_total) AS mean_val,
        SQRT(AVG(order_total * order_total) - AVG(order_total) * AVG(order_total)) AS stddev_val
    FROM order_totals
),
flagged_orders AS (
    SELECT
        ot.order_id, ot.order_total,
        ROUND(gs.mean_val, 2) AS mean_order_val,
        ROUND(gs.stddev_val, 2) AS stddev_order_val,
        ROUND((ot.order_total - gs.mean_val) / gs.stddev_val, 2) AS z_score,
        ROUND(ot.order_total / gs.mean_val, 1) AS ratio_to_mean
    FROM order_totals AS ot CROSS JOIN global_stats AS gs
    WHERE ot.order_total > gs.mean_val + 3.0 * gs.stddev_val
),
primary_category AS (
    SELECT
        fo.order_id,
        COALESCE(ct.product_category_name_english, 'uncategorised') AS primary_category,
        ROW_NUMBER() OVER (PARTITION BY fo.order_id ORDER BY oi.price + oi.freight_value DESC)
            AS item_rank
    FROM flagged_orders AS fo
    LEFT JOIN order_items AS oi ON fo.order_id = oi.order_id
    LEFT JOIN products AS p ON oi.product_id = p.product_id
    LEFT JOIN category_translation AS ct ON p.product_category_name = ct.product_category_name
)
SELECT
    fo.order_id, fo.order_total, fo.mean_order_val, fo.stddev_order_val,
    fo.z_score, fo.ratio_to_mean,
    o.order_purchase_timestamp, pc.primary_category
FROM flagged_orders AS fo
INNER JOIN orders AS o ON fo.order_id = o.order_id
INNER JOIN primary_category AS pc ON fo.order_id = pc.order_id
WHERE pc.item_rank = 1
ORDER BY fo.order_total DESC
"""

SQL_DELIVERY_REVIEW = """
WITH order_review AS (
    SELECT order_id, ROUND(AVG(CAST(review_score AS REAL)), 4) AS avg_review_score
    FROM order_reviews GROUP BY order_id
),
delivery_base AS (
    SELECT
        o.order_id, or2.avg_review_score,
        CAST(JULIANDAY(o.order_delivered_customer_date)
             - JULIANDAY(o.order_purchase_timestamp) AS INTEGER) AS delivery_days
    FROM orders AS o
    INNER JOIN order_review AS or2 ON o.order_id = or2.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_purchase_timestamp IS NOT NULL
),
delivery_bucketed AS (
    SELECT
        order_id, avg_review_score, delivery_days,
        CASE
            WHEN delivery_days <= 7  THEN '0–7 days'
            WHEN delivery_days <= 14 THEN '8–14 days'
            WHEN delivery_days <= 21 THEN '15–21 days'
            WHEN delivery_days <= 30 THEN '22–30 days'
            WHEN delivery_days <= 45 THEN '31–45 days'
            WHEN delivery_days <= 60 THEN '46–60 days'
            ELSE '60+ days'
        END AS delivery_bucket,
        CASE
            WHEN delivery_days <= 7  THEN 1
            WHEN delivery_days <= 14 THEN 2
            WHEN delivery_days <= 21 THEN 3
            WHEN delivery_days <= 30 THEN 4
            WHEN delivery_days <= 45 THEN 5
            WHEN delivery_days <= 60 THEN 6
            ELSE 7
        END AS bucket_order
    FROM delivery_base
)
SELECT
    delivery_bucket,
    COUNT(*) AS order_cnt,
    ROUND(AVG(avg_review_score), 3) AS mean_review_score
FROM delivery_bucketed
GROUP BY delivery_bucket, bucket_order
ORDER BY bucket_order
"""

SQL_REVIEW_STATS = """
WITH order_review AS (
    SELECT order_id, AVG(CAST(review_score AS REAL)) AS avg_score
    FROM order_reviews GROUP BY order_id
),
delivery AS (
    SELECT
        o.order_id,
        CAST(JULIANDAY(o.order_delivered_customer_date)
             - JULIANDAY(o.order_purchase_timestamp) AS INTEGER) AS delivery_days,
        CASE WHEN JULIANDAY(o.order_delivered_customer_date)
                  > JULIANDAY(o.order_estimated_delivery_date) THEN 1 ELSE 0 END AS is_late
    FROM orders AS o
    WHERE o.order_status = 'delivered'
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_purchase_timestamp IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
),
joined AS (
    SELECT d.delivery_days, d.is_late, r.avg_score
    FROM delivery AS d INNER JOIN order_review AS r ON d.order_id = r.order_id
),
stats AS (
    SELECT
        COUNT(*) AS n,
        AVG(CAST(delivery_days AS REAL)) AS mean_x,
        AVG(avg_score) AS mean_y,
        AVG(CAST(delivery_days AS REAL) * avg_score) AS mean_xy,
        AVG(CAST(delivery_days AS REAL) * CAST(delivery_days AS REAL)) AS mean_x2,
        AVG(avg_score * avg_score) AS mean_y2
    FROM joined
)
SELECT
    s.n AS review_order_pairs,
    ROUND(
        (s.mean_xy - s.mean_x * s.mean_y)
        / (SQRT(s.mean_x2 - s.mean_x * s.mean_x) * SQRT(s.mean_y2 - s.mean_y * s.mean_y)),
        4
    ) AS pearson_r,
    ROUND((SELECT AVG(j.avg_score) FROM joined AS j WHERE j.is_late = 0), 3)
        AS mean_score_ontime,
    ROUND((SELECT AVG(j.avg_score) FROM joined AS j WHERE j.is_late = 1), 3)
        AS mean_score_late
FROM stats AS s
"""

# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
BRAND_BLUE = "#1f6feb"
BRAND_ORANGE = "#f78166"
BRAND_GREEN = "#3fb950"
BRAND_GREY = "#8b949e"

PLOTLY_TEMPLATE = "plotly_white"

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.image(str(_PROJECT_ROOT / "img" / "banner.png"), use_container_width=True)
    st.markdown("## Olist BI Dashboard")
    st.markdown(
        "End-to-end analytics on the "
        "[Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) "
        "dataset (Sep 2016 – Oct 2018)."
    )
    st.markdown("---")
    st.markdown("**Navigate**")
    page = st.radio(
        label="Section",
        options=["📈 Revenue", "🔄 Retention", "🚨 Anomalies"],
        label_visibility="collapsed",
    )
    st.markdown("---")
    st.caption("Built with Streamlit · Data: CC BY-NC-SA 4.0")

# ---------------------------------------------------------------------------
# ── PAGE 1: REVENUE ──────────────────────────────────────────────────────────
# ---------------------------------------------------------------------------
if page == "📈 Revenue":
    st.title("📈 Revenue Analytics")
    st.markdown(
        "All figures are for **delivered orders** with `payment_value > 0`.  "
        "Delivered revenue ends August 2018; Sep/Oct 2018 orders were cancelled or "
        "still in transit at the dataset cutoff."
    )

    # ── KPI row ──────────────────────────────────────────────────────────────
    with st.spinner("Loading…"):
        df_aov = query(SQL_OVERALL_AOV)
        df_monthly = query(SQL_MONTHLY_REVENUE)

    # Compute MoM growth in Python (avoids LAG() SQLite version issues)
    df_monthly = df_monthly.sort_values("order_month").reset_index(drop=True)
    df_monthly["prev_month_revenue"] = df_monthly["monthly_revenue"].shift(1)
    df_monthly["mom_growth_pct"] = (
        (df_monthly["monthly_revenue"] - df_monthly["prev_month_revenue"])
        / df_monthly["prev_month_revenue"]
        * 100
    ).round(2)

    if df_aov.empty or df_monthly.empty:
        st.error("Database query returned no rows. Try rebooting the app to rebuild the database.")
        st.stop()

    total_rev = df_aov["total_revenue"].iloc[0]
    total_orders = df_aov["total_orders"].iloc[0]
    overall_aov = df_aov["overall_aov"].iloc[0]

    jan17 = df_monthly.loc[df_monthly["order_month"] == "2017-01", "monthly_revenue"]
    nov17 = df_monthly.loc[df_monthly["order_month"] == "2017-11", "monthly_revenue"]
    growth_ratio = (
        round(float(nov17.iloc[0]) / float(jan17.iloc[0]), 1)
        if not jan17.empty and not nov17.empty
        else "—"
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Revenue", f"R$ {total_rev:,.0f}")
    k2.metric("Delivered Orders", f"{total_orders:,}")
    k3.metric("Overall AOV", f"R$ {overall_aov:,.2f}")
    k4.metric("Jan→Nov 2017 Growth", f"{growth_ratio}×")

    st.markdown("---")

    # ── Monthly revenue + MoM growth ─────────────────────────────────────────
    st.subheader("Monthly Revenue & Month-over-Month Growth")

    fig_rev = make_subplots(specs=[[{"secondary_y": True}]])

    fig_rev.add_trace(
        go.Bar(
            x=df_monthly["order_month"],
            y=df_monthly["monthly_revenue"],
            name="Monthly Revenue (R$)",
            marker_color=BRAND_BLUE,
            opacity=0.85,
        ),
        secondary_y=False,
    )

    mom = df_monthly.dropna(subset=["mom_growth_pct"])
    fig_rev.add_trace(
        go.Scatter(
            x=mom["order_month"],
            y=mom["mom_growth_pct"],
            name="MoM Growth %",
            mode="lines+markers",
            line=dict(color=BRAND_ORANGE, width=2),
            marker=dict(size=6),
        ),
        secondary_y=True,
    )

    fig_rev.update_layout(
        template=PLOTLY_TEMPLATE,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
        height=420,
        margin=dict(t=40),
    )
    fig_rev.update_yaxes(title_text="Revenue (R$)", secondary_y=False)
    fig_rev.update_yaxes(title_text="MoM Growth (%)", secondary_y=True)
    fig_rev.update_xaxes(title_text="Month")

    st.plotly_chart(fig_rev, use_container_width=True)

    # ── Monthly AOV ──────────────────────────────────────────────────────────
    st.subheader("Average Order Value Over Time")

    df_monthly_aov = query(SQL_MONTHLY_AOV)

    fig_aov = px.line(
        df_monthly_aov,
        x="order_month",
        y="avg_order_value",
        markers=True,
        labels={"order_month": "Month", "avg_order_value": "AOV (R$)"},
        template=PLOTLY_TEMPLATE,
        color_discrete_sequence=[BRAND_GREEN],
    )
    fig_aov.update_layout(height=360, margin=dict(t=30))
    fig_aov.add_hline(
        y=overall_aov,
        line_dash="dash",
        line_color=BRAND_GREY,
        annotation_text=f"Overall AOV R${overall_aov:.2f}",
        annotation_position="top right",
    )
    st.plotly_chart(fig_aov, use_container_width=True)

    st.markdown("---")

    # ── Category & State side-by-side ─────────────────────────────────────────
    col_cat, col_state = st.columns(2)

    with col_cat:
        st.subheader("Revenue by Category (Top 15)")
        df_cat = query(SQL_CATEGORY_REVENUE).head(15)

        fig_cat = px.bar(
            df_cat.sort_values("total_revenue"),
            x="total_revenue",
            y="category_en",
            orientation="h",
            text="revenue_share_pct",
            labels={"total_revenue": "Revenue (R$)", "category_en": "Category"},
            template=PLOTLY_TEMPLATE,
            color_discrete_sequence=[BRAND_BLUE],
        )
        fig_cat.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_cat.update_layout(height=480, margin=dict(t=20, r=60))
        st.plotly_chart(fig_cat, use_container_width=True)

    with col_state:
        st.subheader("Revenue by Customer State")
        df_state = query(SQL_STATE_REVENUE)

        top_n_state = st.slider("Show top N states", 5, 27, 10, key="state_slider")
        df_state_top = df_state.head(top_n_state)

        fig_state = px.bar(
            df_state_top.sort_values("total_revenue"),
            x="total_revenue",
            y="customer_state",
            orientation="h",
            text="revenue_share_pct",
            hover_data={"order_cnt": True, "avg_order_value": True},
            labels={
                "total_revenue": "Revenue (R$)",
                "customer_state": "State",
                "order_cnt": "Orders",
                "avg_order_value": "AOV (R$)",
            },
            template=PLOTLY_TEMPLATE,
            color_discrete_sequence=[BRAND_ORANGE],
        )
        fig_state.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_state.update_layout(height=480, margin=dict(t=20, r=60))
        st.plotly_chart(fig_state, use_container_width=True)

    # ── Raw table ─────────────────────────────────────────────────────────────
    with st.expander("📊 Raw monthly data"):
        st.dataframe(
            df_monthly.rename(columns={
                "order_month": "Month",
                "monthly_revenue": "Revenue (R$)",
                "order_cnt": "Orders",
                "mom_growth_pct": "MoM Growth %",
            }),
            use_container_width=True,
            hide_index=True,
        )


# ---------------------------------------------------------------------------
# ── PAGE 2: RETENTION ────────────────────────────────────────────────────────
# ---------------------------------------------------------------------------
elif page == "🔄 Retention":
    st.title("🔄 Customer Retention")
    st.markdown(
        "Return rates use **follow-up-restricted denominators** to avoid "
        "right-censoring bias — only customers with sufficient time remaining "
        "in the dataset are included in each window."
    )

    with st.spinner("Loading…"):
        df_rates = query(SQL_RETURN_RATES)
        df_ret_state = query(SQL_RETENTION_BY_STATE)
        df_buckets = query(SQL_TIME_BUCKETS)
        df_cohort = query(SQL_COHORT_RETENTION)

    # ── KPI row ──────────────────────────────────────────────────────────────
    r = df_rates.iloc[0]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("30-day Return Rate", f"{r['return_rate_30d_pct']:.2f}%",
              help=f"{int(r['returned_30d']):,} of {int(r['obs_30d']):,} customers")
    k2.metric("90-day Return Rate", f"{r['return_rate_90d_pct']:.2f}%",
              help=f"{int(r['returned_90d']):,} of {int(r['obs_90d']):,} customers")
    k3.metric("All-time Repeat Rate", f"{r['distinct_day_rate_pct']:.2f}%",
              help=f"{int(r['distinct_day_repeaters']):,} of {int(r['total_delivered_customers']):,} customers")
    k4.metric("Total Delivered Customers", f"{int(r['total_delivered_customers']):,}")

    st.markdown("---")

    # ── Return rate funnel + time-to-second side by side ─────────────────────
    col_funnel, col_bucket = st.columns(2)

    with col_funnel:
        st.subheader("Return Rate Comparison")

        rate_data = pd.DataFrame({
            "Window": ["30-day (follow-up restricted)", "90-day (follow-up restricted)",
                       "All-time distinct-day rate"],
            "Rate (%)": [
                float(r["return_rate_30d_pct"]),
                float(r["return_rate_90d_pct"]),
                float(r["distinct_day_rate_pct"]),
            ],
            "Denominator": [
                int(r["obs_30d"]), int(r["obs_90d"]),
                int(r["total_delivered_customers"]),
            ],
        })

        fig_rates = px.bar(
            rate_data,
            x="Window",
            y="Rate (%)",
            text="Rate (%)",
            color="Window",
            color_discrete_sequence=[BRAND_BLUE, BRAND_ORANGE, BRAND_GREEN],
            template=PLOTLY_TEMPLATE,
        )
        fig_rates.update_traces(texttemplate="%{text:.2f}%", textposition="outside")
        fig_rates.update_layout(
            showlegend=False, height=380, margin=dict(t=30),
            yaxis=dict(range=[0, max(rate_data["Rate (%)"]) * 1.4]),
        )
        st.plotly_chart(fig_rates, use_container_width=True)

    with col_bucket:
        st.subheader("Time to Second Order")

        fig_bucket = px.bar(
            df_buckets,
            x="day_bucket",
            y="pct_of_repeats",
            text="pct_of_repeats",
            labels={"day_bucket": "Days to Second Order", "pct_of_repeats": "% of Repeat Buyers"},
            template=PLOTLY_TEMPLATE,
            color_discrete_sequence=[BRAND_ORANGE],
        )
        fig_bucket.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig_bucket.update_layout(height=380, margin=dict(t=30))
        st.plotly_chart(fig_bucket, use_container_width=True)

    st.markdown("---")

    # ── Retention by state ───────────────────────────────────────────────────
    st.subheader("90-Day Return Rate by State (min 100 customers)")

    # Wilson CI
    def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
        if n == 0:
            return 0.0, 0.0
        p = k / n
        centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
        margin = (z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))) / (1 + z**2 / n)
        return max(0.0, centre - margin) * 100, (centre + margin) * 100

    df_ret_state["ci_low"] = df_ret_state.apply(
        lambda row: wilson_ci(int(row["returned_90d"]), int(row["total_customers"]))[0], axis=1
    )
    df_ret_state["ci_high"] = df_ret_state.apply(
        lambda row: wilson_ci(int(row["returned_90d"]), int(row["total_customers"]))[1], axis=1
    )
    df_ret_state["ci_low_err"] = df_ret_state["return_rate_90d_pct"] - df_ret_state["ci_low"]
    df_ret_state["ci_high_err"] = df_ret_state["ci_high"] - df_ret_state["return_rate_90d_pct"]

    national_rate = float(r["return_rate_90d_pct"])

    fig_state_ret = go.Figure()
    fig_state_ret.add_trace(go.Bar(
        x=df_ret_state["customer_state"],
        y=df_ret_state["return_rate_90d_pct"],
        error_y=dict(
            type="data",
            symmetric=False,
            array=df_ret_state["ci_high_err"].tolist(),
            arrayminus=df_ret_state["ci_low_err"].tolist(),
        ),
        marker_color=BRAND_BLUE,
        name="90-day Rate",
        hovertemplate=(
            "<b>%{x}</b><br>Rate: %{y:.2f}%<br>"
            "Customers: %{customdata[0]:,}<extra></extra>"
        ),
        customdata=df_ret_state[["total_customers"]].values,
    ))
    fig_state_ret.add_hline(
        y=national_rate,
        line_dash="dash",
        line_color=BRAND_ORANGE,
        annotation_text=f"National 90d rate {national_rate:.2f}%",
        annotation_position="top right",
    )
    fig_state_ret.update_layout(
        template=PLOTLY_TEMPLATE,
        xaxis_title="State",
        yaxis_title="90-day Return Rate (%)",
        height=420,
        margin=dict(t=30),
    )
    st.plotly_chart(fig_state_ret, use_container_width=True)
    st.caption(
        "Error bars are 95% Wilson confidence intervals.  "
        "No state differs significantly from the national rate after Bonferroni correction."
    )

    st.markdown("---")

    # ── Cohort heatmap ───────────────────────────────────────────────────────
    st.subheader("Cohort Retention Heatmap")
    st.markdown(
        "Month age is calendar-month difference, not rolling 30 days.  "
        "Cohorts with size < 50 (2016-09, 2016-12) excluded from the heatmap.  "
        "2018-08 dropped (month 0 only)."
    )

    df_cohort_filtered = df_cohort[
        (df_cohort["tiny_cohort_flag"] == 0) & (df_cohort["cohort_month"] < "2018-08")
    ]

    pivot = df_cohort_filtered.pivot(
        index="cohort_month", columns="month_age", values="retention_pct"
    )

    # Drop month 0 (always 100 %) to keep the heatmap readable
    if 0 in pivot.columns:
        pivot = pivot.drop(columns=[0])

    fig_cohort = px.imshow(
        pivot,
        color_continuous_scale="Blues",
        zmin=0,
        zmax=10,
        labels=dict(x="Month Age", y="Cohort", color="Retention %"),
        aspect="auto",
        template=PLOTLY_TEMPLATE,
        text_auto=".1f",
    )
    fig_cohort.update_coloraxes(colorbar_title="Ret %")
    fig_cohort.update_layout(height=520, margin=dict(t=30))
    st.plotly_chart(fig_cohort, use_container_width=True)

    avg_m1 = df_cohort_filtered.loc[df_cohort_filtered["month_age"] == 1, "retention_pct"].mean()
    st.info(
        f"Average month-1 retention across 19 observed mature cohorts: **{avg_m1:.2f}%**"
    )


# ---------------------------------------------------------------------------
# ── PAGE 3: ANOMALIES ────────────────────────────────────────────────────────
# ---------------------------------------------------------------------------
else:
    st.title("🚨 Anomaly Detection")
    st.markdown(
        "Three anomaly types: **daily revenue spikes**, "
        "**high-value payment outliers**, and **delivery time outliers**.  "
        "All thresholds are data-driven (mean ± 3σ or Z > 2)."
    )

    with st.spinner("Loading…"):
        df_daily = query(SQL_DAILY_REVENUE)
        df_payments = query(SQL_PAYMENT_OUTLIERS)
        df_del_review = query(SQL_DELIVERY_REVIEW)
        df_review_stats = query(SQL_REVIEW_STATS)

    # ── KPI row ──────────────────────────────────────────────────────────────
    n_spikes = int(df_daily["is_anomaly"].sum())
    n_pay_out = len(df_payments)
    rs = df_review_stats.iloc[0]
    pearson_r = float(rs["pearson_r"])

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Revenue Z-score Spikes", n_spikes, help="Z > 2.0 from 2017-01-05")
    k2.metric("Payment Outliers", f"{n_pay_out:,}", help="Orders > mean + 3σ")
    k3.metric("Pearson r (delivery vs review)", f"{pearson_r:.4f}",
              help=f"n = {int(rs['review_order_pairs']):,} order-review pairs")
    k4.metric("On-time vs Late Review Δ",
              f"{float(rs['mean_score_ontime']):.3f} vs {float(rs['mean_score_late']):.3f}",
              help="Mean review score: on-time orders vs late orders")

    st.markdown("---")

    # ── Daily revenue anomalies ───────────────────────────────────────────────
    st.subheader("Daily Revenue — Z-score Spikes")

    # Compute 7-day centred rolling median ratio in Python (as in eda.py)
    df_daily["order_day"] = pd.to_datetime(df_daily["order_day"])
    df_daily = df_daily.sort_values("order_day")
    df_daily["rolling_median"] = (
        df_daily["daily_revenue"].rolling(window=7, center=True, min_periods=1).median()
    )
    df_daily["median_ratio"] = df_daily["daily_revenue"] / df_daily["rolling_median"]
    df_daily["is_low"] = df_daily["median_ratio"] < 0.5

    fig_daily = go.Figure()

    # Normal days
    normal = df_daily[df_daily["is_anomaly"] == 0]
    fig_daily.add_trace(go.Scatter(
        x=normal["order_day"], y=normal["daily_revenue"],
        mode="lines", name="Daily Revenue", line=dict(color=BRAND_BLUE, width=1.5),
    ))

    # Z-score spikes
    spikes = df_daily[df_daily["is_anomaly"] == 1]
    fig_daily.add_trace(go.Scatter(
        x=spikes["order_day"], y=spikes["daily_revenue"],
        mode="markers", name="Z-score Spike (z > 2)",
        marker=dict(color=BRAND_ORANGE, size=10, symbol="diamond"),
        hovertemplate="<b>%{x|%Y-%m-%d}</b><br>Revenue: R$%{y:,.0f}<br>%{customdata}<extra></extra>",
        customdata=spikes["likely_cause"].values,
    ))

    # Rolling-median lows
    lows = df_daily[df_daily["is_low"]]
    fig_daily.add_trace(go.Scatter(
        x=lows["order_day"], y=lows["daily_revenue"],
        mode="markers", name="Rolling-median Low (ratio < 0.5)",
        marker=dict(color=BRAND_GREY, size=8, symbol="circle-open"),
    ))

    # Mean line
    mean_rev = df_daily["mean_daily_rev"].iloc[0]
    fig_daily.add_hline(
        y=mean_rev, line_dash="dot", line_color=BRAND_GREY,
        annotation_text=f"Mean R${mean_rev:,.0f}", annotation_position="top left",
    )

    fig_daily.update_layout(
        template=PLOTLY_TEMPLATE, height=440, margin=dict(t=30),
        xaxis_title="Date", yaxis_title="Revenue (R$)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
    )
    st.plotly_chart(fig_daily, use_container_width=True)

    with st.expander("Show anomaly days"):
        anomaly_days = df_daily[df_daily["is_anomaly"] == 1][
            ["order_day", "daily_revenue", "z_score", "likely_cause"]
        ].rename(columns={
            "order_day": "Date",
            "daily_revenue": "Revenue (R$)",
            "z_score": "Z-score",
            "likely_cause": "Likely Cause",
        })
        st.dataframe(anomaly_days, use_container_width=True, hide_index=True)

    st.markdown("---")

    # ── Payment outliers ──────────────────────────────────────────────────────
    st.subheader("High-Value Payment Outliers")

    col_pay1, col_pay2 = st.columns([2, 1])

    with col_pay1:
        # Distribution of outlier order values
        fig_pay = px.histogram(
            df_payments,
            x="order_total",
            nbins=40,
            labels={"order_total": "Order Total (R$)", "count": "Count"},
            template=PLOTLY_TEMPLATE,
            color_discrete_sequence=[BRAND_BLUE],
        )
        fig_pay.add_vline(
            x=float(df_payments["mean_order_val"].iloc[0]),
            line_dash="dash", line_color=BRAND_GREY,
            annotation_text="Mean", annotation_position="top right",
        )
        threshold = float(df_payments["mean_order_val"].iloc[0]) + 3 * float(df_payments["stddev_order_val"].iloc[0])
        fig_pay.add_vline(
            x=threshold,
            line_dash="dot", line_color=BRAND_ORANGE,
            annotation_text="Mean + 3σ threshold", annotation_position="top right",
        )
        fig_pay.update_layout(height=360, margin=dict(t=30))
        st.plotly_chart(fig_pay, use_container_width=True)

    with col_pay2:
        st.metric("Outlier Orders", f"{n_pay_out:,}")
        st.metric("Threshold", f"R$ {threshold:,.0f}")
        st.metric("Top Outlier", f"R$ {df_payments['order_total'].max():,.0f}")
        st.metric(
            "Top Category",
            df_payments["primary_category"].value_counts().index[0],
        )

    with st.expander("Top 20 outlier orders"):
        st.dataframe(
            df_payments.head(20)[
                ["order_id", "order_total", "z_score", "ratio_to_mean",
                 "primary_category", "order_purchase_timestamp"]
            ].rename(columns={
                "order_id": "Order ID",
                "order_total": "Total (R$)",
                "z_score": "Z-score",
                "ratio_to_mean": "× Mean",
                "primary_category": "Category",
                "order_purchase_timestamp": "Purchase Date",
            }),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("---")

    # ── Delivery vs review score ──────────────────────────────────────────────
    st.subheader("Delivery Time vs Review Score (Observational Association)")

    fig_del = make_subplots(specs=[[{"secondary_y": True}]])

    fig_del.add_trace(
        go.Bar(
            x=df_del_review["delivery_bucket"],
            y=df_del_review["mean_review_score"],
            name="Mean Review Score",
            marker_color=BRAND_BLUE,
            opacity=0.85,
        ),
        secondary_y=False,
    )
    fig_del.add_trace(
        go.Scatter(
            x=df_del_review["delivery_bucket"],
            y=df_del_review["order_cnt"],
            name="Order Count",
            mode="lines+markers",
            line=dict(color=BRAND_ORANGE, width=2),
            marker=dict(size=7),
        ),
        secondary_y=True,
    )

    fig_del.update_layout(
        template=PLOTLY_TEMPLATE, height=400, margin=dict(t=30),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig_del.update_yaxes(title_text="Mean Review Score (1–5)", secondary_y=False, range=[0, 5.5])
    fig_del.update_yaxes(title_text="Order Count", secondary_y=True)
    fig_del.update_xaxes(title_text="Delivery Time Bucket")

    st.plotly_chart(fig_del, use_container_width=True)

    st.info(
        f"**Pearson r = {pearson_r:.4f}** across "
        f"{int(rs['review_order_pairs']):,} order–review pairs.  "
        f"On-time mean score: **{float(rs['mean_score_ontime']):.3f}** | "
        f"Late mean score: **{float(rs['mean_score_late']):.3f}**.  "
        "This is an observational association, not a causal estimate."
    )

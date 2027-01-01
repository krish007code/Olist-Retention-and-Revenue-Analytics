"""
dashboard/app.py
----------------
Streamlit interactive BI dashboard for the Olist Retention & Revenue Analytics
project.  Reads directly from olist.db (SQLite) at the project root.

Run locally:
    streamlit run dashboard/app.py

Deploy to Streamlit Community Cloud:
    Set the main file path to: dashboard/app.py
    The app builds olist.db from the committed CSVs on first run automatically.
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
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Olist BI Dashboard",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_PROJECT_ROOT = _HERE.parent
DB_PATH = _PROJECT_ROOT / "olist.db"
DATA_DIR = _PROJECT_ROOT / "data" / "archive"

CSV_TABLE_MAP: dict[str, str] = {
    "olist_customers_dataset":          "customers",
    "olist_order_items_dataset":        "order_items",
    "olist_order_payments_dataset":     "order_payments",
    "olist_order_reviews_dataset":      "order_reviews",
    "olist_orders_dataset":             "orders",
    "olist_products_dataset":           "products",
    "olist_sellers_dataset":            "sellers",
    "product_category_name_translation": "category_translation",
}

# ---------------------------------------------------------------------------
# Bootstrap: build olist.db from CSVs if missing or too small.
# Runs synchronously at module load — no st.rerun() needed.
# ---------------------------------------------------------------------------
def _bootstrap_db() -> None:
    if DB_PATH.exists() and DB_PATH.stat().st_size > 1_000_000:
        return

    missing = [s for s in CSV_TABLE_MAP if not (DATA_DIR / f"{s}.csv").exists()]
    if missing:
        st.error(
            f"Cannot build database. Missing CSVs in data/archive/: {missing}. "
            "Download from https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
        )
        st.stop()

    progress = st.progress(0, text="Building database from CSVs (first run only)...")
    conn = sqlite3.connect(str(DB_PATH))
    items = list(CSV_TABLE_MAP.items())
    for i, (stem, table) in enumerate(items):
        df = pd.read_csv(DATA_DIR / f"{stem}.csv", low_memory=False)
        df.columns = [c.strip().lower().lstrip("\ufeff") for c in df.columns]
        df.to_sql(table, conn, if_exists="replace", index=False)
        progress.progress((i + 1) / len(items), text=f"Loaded {table}")
    conn.close()
    progress.empty()


_bootstrap_db()


# ---------------------------------------------------------------------------
# DB helper — fresh connection per call, results cached by Streamlit
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def query(sql: str) -> pd.DataFrame:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    df = pd.read_sql(sql, conn)
    conn.close()
    return df


def _require(df: pd.DataFrame, label: str) -> pd.DataFrame:
    """Stop with a clear message if a query returned no rows."""
    if df.empty:
        st.error(
            f"Query '{label}' returned no data. "
            "Try rebooting the app from the Streamlit Cloud menu to rebuild the database."
        )
        st.stop()
    return df


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------
SQL_MONTHLY_REVENUE = """
SELECT
    STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month,
    ROUND(SUM(op.payment_value), 2) AS monthly_revenue,
    COUNT(DISTINCT o.order_id) AS order_cnt
FROM orders o
INNER JOIN order_payments op ON o.order_id = op.order_id
WHERE o.order_status = 'delivered' AND op.payment_value > 0
GROUP BY 1
ORDER BY 1
"""

SQL_OVERALL_AOV = """
WITH ot AS (
    SELECT op.order_id, SUM(op.payment_value) AS order_value
    FROM order_payments op
    INNER JOIN orders o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id
)
SELECT
    ROUND(SUM(order_value), 2)              AS total_revenue,
    COUNT(order_id)                          AS total_orders,
    ROUND(SUM(order_value)/COUNT(order_id), 2) AS overall_aov
FROM ot
"""

SQL_MONTHLY_AOV = """
WITH ot AS (
    SELECT op.order_id,
           SUM(op.payment_value) AS order_value,
           STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM order_payments op
    INNER JOIN orders o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id, order_month
)
SELECT order_month,
       ROUND(AVG(order_value), 2) AS avg_order_value,
       COUNT(order_id)             AS order_cnt
FROM ot
GROUP BY order_month
ORDER BY order_month
"""

SQL_CATEGORY_REVENUE = """
WITH order_totals AS (
    SELECT op.order_id, ROUND(SUM(op.payment_value), 2) AS order_total
    FROM order_payments op
    INNER JOIN orders o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id
),
item_value AS (
    SELECT oi.order_id, oi.product_id,
           oi.price + oi.freight_value AS iv,
           SUM(oi.price + oi.freight_value) OVER (PARTITION BY oi.order_id) AS order_iv
    FROM order_items oi
    INNER JOIN order_totals ot ON oi.order_id = ot.order_id
),
allocated AS (
    SELECT iv.order_id,
           COALESCE(ct.product_category_name_english, 'uncategorised') AS category_en,
           ot.order_total * (iv.iv / iv.order_iv) AS alloc_rev
    FROM item_value iv
    INNER JOIN order_totals ot ON iv.order_id = ot.order_id
    LEFT JOIN products p ON iv.product_id = p.product_id
    LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
),
agg AS (
    SELECT category_en,
           ROUND(SUM(alloc_rev), 2)     AS total_revenue,
           COUNT(DISTINCT order_id)     AS order_cnt
    FROM allocated
    GROUP BY category_en
)
SELECT category_en, total_revenue, order_cnt,
       ROUND(100.0 * total_revenue / SUM(total_revenue) OVER (), 2) AS revenue_share_pct
FROM agg
ORDER BY total_revenue DESC
LIMIT 20
"""

SQL_STATE_REVENUE = """
WITH os AS (
    SELECT o.order_id, c.customer_state, SUM(op.payment_value) AS order_value
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    INNER JOIN order_payments op ON o.order_id = op.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY o.order_id, c.customer_state
)
SELECT customer_state,
       ROUND(SUM(order_value), 2)   AS total_revenue,
       COUNT(DISTINCT order_id)     AS order_cnt,
       ROUND(AVG(order_value), 2)   AS avg_order_value,
       ROUND(100.0 * SUM(order_value) / SUM(SUM(order_value)) OVER (), 2) AS revenue_share_pct
FROM os
GROUP BY customer_state
ORDER BY total_revenue DESC
"""

SQL_RETURN_RATES = """
WITH first_day AS (
    SELECT c.customer_unique_id,
           MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
second_day AS (
    SELECT c.customer_unique_id,
           MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    INNER JOIN first_day f ON c.customer_unique_id = f.customer_unique_id
    WHERE o.order_status = 'delivered'
      AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),
flags AS (
    SELECT
        f.customer_unique_id,
        CASE WHEN f.first_day <= '2018-07-30' THEN 1 ELSE 0 END AS is_obs_30d,
        CASE WHEN f.first_day <= '2018-07-30'
                  AND s.second_day IS NOT NULL
                  AND CAST(JULIANDAY(s.second_day)-JULIANDAY(f.first_day) AS INTEGER) <= 30
             THEN 1 ELSE 0 END AS is_ret_30d,
        CASE WHEN f.first_day <= '2018-05-31' THEN 1 ELSE 0 END AS is_obs_90d,
        CASE WHEN f.first_day <= '2018-05-31'
                  AND s.second_day IS NOT NULL
                  AND CAST(JULIANDAY(s.second_day)-JULIANDAY(f.first_day) AS INTEGER) <= 90
             THEN 1 ELSE 0 END AS is_ret_90d,
        CASE WHEN s.second_day IS NOT NULL THEN 1 ELSE 0 END AS is_dd_repeater
    FROM first_day f
    LEFT JOIN second_day s ON f.customer_unique_id = s.customer_unique_id
)
SELECT
    COUNT(*)                                                    AS total_delivered_customers,
    SUM(is_obs_30d)                                             AS obs_30d,
    SUM(is_ret_30d)                                             AS returned_30d,
    ROUND(100.0*SUM(is_ret_30d)/SUM(is_obs_30d), 4)            AS return_rate_30d_pct,
    SUM(is_obs_90d)                                             AS obs_90d,
    SUM(is_ret_90d)                                             AS returned_90d,
    ROUND(100.0*SUM(is_ret_90d)/SUM(is_obs_90d), 4)            AS return_rate_90d_pct,
    SUM(is_dd_repeater)                                         AS distinct_day_repeaters,
    ROUND(100.0*SUM(is_dd_repeater)/COUNT(*), 4)                AS distinct_day_rate_pct
FROM flags
"""

SQL_RETENTION_BY_STATE = """
WITH first_day AS (
    SELECT c.customer_unique_id,
           MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
primary_state AS (
    SELECT customer_unique_id, customer_state
    FROM (
        SELECT c.customer_unique_id, c.customer_state,
               ROW_NUMBER() OVER (
                   PARTITION BY c.customer_unique_id
                   ORDER BY COUNT(*) DESC, c.customer_state
               ) AS rn
        FROM orders o
        INNER JOIN customers c ON o.customer_id = c.customer_id
        WHERE o.order_status = 'delivered'
        GROUP BY c.customer_unique_id, c.customer_state
    ) WHERE rn = 1
),
second_day AS (
    SELECT c.customer_unique_id,
           MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    INNER JOIN first_day f ON c.customer_unique_id = f.customer_unique_id
    WHERE o.order_status = 'delivered'
      AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),
combined AS (
    SELECT f.customer_unique_id,
           CASE WHEN s.second_day IS NOT NULL
                     AND CAST(JULIANDAY(s.second_day)-JULIANDAY(f.first_day) AS INTEGER) <= 90
                THEN 1 ELSE 0 END AS is_ret_90d
    FROM first_day f
    LEFT JOIN second_day s ON f.customer_unique_id = s.customer_unique_id
    WHERE f.first_day <= '2018-05-31'
)
SELECT ps.customer_state,
       COUNT(*)                                      AS total_customers,
       SUM(c.is_ret_90d)                             AS returned_90d,
       ROUND(100.0*SUM(c.is_ret_90d)/COUNT(*), 2)   AS return_rate_90d_pct
FROM combined c
INNER JOIN primary_state ps ON c.customer_unique_id = ps.customer_unique_id
GROUP BY ps.customer_state
HAVING total_customers >= 100
ORDER BY return_rate_90d_pct DESC
"""

SQL_TIME_BUCKETS = """
WITH first_day AS (
    SELECT c.customer_unique_id,
           MIN(DATE(o.order_purchase_timestamp)) AS first_day
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
second_day AS (
    SELECT c.customer_unique_id,
           MIN(DATE(o.order_purchase_timestamp)) AS second_day
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    INNER JOIN first_day f ON c.customer_unique_id = f.customer_unique_id
    WHERE o.order_status = 'delivered'
      AND DATE(o.order_purchase_timestamp) > f.first_day
    GROUP BY c.customer_unique_id
),
days AS (
    SELECT CAST(JULIANDAY(s.second_day)-JULIANDAY(f.first_day) AS INTEGER) AS d
    FROM first_day f
    INNER JOIN second_day s ON f.customer_unique_id = s.customer_unique_id
),
bucketed AS (
    SELECT d,
           CASE WHEN d<=30 THEN '0-30 days' WHEN d<=60 THEN '31-60 days'
                WHEN d<=90 THEN '61-90 days' WHEN d<=180 THEN '91-180 days'
                WHEN d<=365 THEN '181-365 days' ELSE '365+ days' END AS day_bucket,
           CASE WHEN d<=30 THEN 1 WHEN d<=60 THEN 2 WHEN d<=90 THEN 3
                WHEN d<=180 THEN 4 WHEN d<=365 THEN 5 ELSE 6 END AS bucket_order
    FROM days
)
SELECT day_bucket,
       COUNT(*) AS customer_cnt,
       ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER (), 2) AS pct_of_repeats
FROM bucketed
GROUP BY day_bucket, bucket_order
ORDER BY bucket_order
"""

SQL_COHORT_RETENTION = """
WITH first_orders AS (
    SELECT c.customer_unique_id,
           STRFTIME('%Y-%m', MIN(o.order_purchase_timestamp)) AS cohort_month
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
cohort_sizes AS (
    SELECT cohort_month,
           COUNT(DISTINCT customer_unique_id) AS cohort_size,
           CASE WHEN COUNT(DISTINCT customer_unique_id)<50 THEN 1 ELSE 0 END AS tiny_cohort_flag
    FROM first_orders
    GROUP BY cohort_month
),
all_orders AS (
    SELECT c.customer_unique_id,
           STRFTIME('%Y-%m', o.order_purchase_timestamp) AS order_month
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id, order_month
),
joined AS (
    SELECT fo.customer_unique_id, fo.cohort_month,
           (CAST(SUBSTR(ao.order_month,1,4) AS INTEGER)
            - CAST(SUBSTR(fo.cohort_month,1,4) AS INTEGER))*12
           + CAST(SUBSTR(ao.order_month,6,2) AS INTEGER)
           - CAST(SUBSTR(fo.cohort_month,6,2) AS INTEGER) AS month_age
    FROM first_orders fo
    INNER JOIN all_orders ao ON fo.customer_unique_id = ao.customer_unique_id
),
activity AS (
    SELECT cohort_month, month_age,
           COUNT(DISTINCT customer_unique_id) AS active_customers
    FROM joined
    WHERE month_age <= 12
    GROUP BY cohort_month, month_age
)
SELECT a.cohort_month, a.month_age, a.active_customers,
       cs.cohort_size, cs.tiny_cohort_flag,
       ROUND(100.0*a.active_customers/cs.cohort_size, 2) AS retention_pct
FROM activity a
INNER JOIN cohort_sizes cs ON a.cohort_month = cs.cohort_month
ORDER BY a.cohort_month, a.month_age
"""

SQL_DAILY_REVENUE = """
WITH aw AS (
    SELECT DATE(o.order_purchase_timestamp) AS order_day,
           ROUND(SUM(op.payment_value), 2)   AS daily_revenue,
           COUNT(DISTINCT o.order_id)         AS order_cnt
    FROM orders o
    INNER JOIN order_payments op ON o.order_id = op.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
      AND DATE(o.order_purchase_timestamp) >= '2017-01-05'
    GROUP BY DATE(o.order_purchase_timestamp)
),
gs AS (
    SELECT AVG(daily_revenue) AS mean_rev,
           SQRT(AVG(daily_revenue*daily_revenue)-AVG(daily_revenue)*AVG(daily_revenue)) AS std_rev
    FROM aw
),
scored AS (
    SELECT aw.order_day, aw.daily_revenue, aw.order_cnt,
           gs.mean_rev, gs.std_rev,
           ROUND((aw.daily_revenue-gs.mean_rev)/gs.std_rev, 2) AS z_score
    FROM aw CROSS JOIN gs
)
SELECT order_day, daily_revenue, order_cnt, z_score,
       ROUND(mean_rev, 2) AS mean_daily_rev,
       ROUND(std_rev, 2)  AS stddev_daily_rev,
       CASE WHEN z_score > 2.0 THEN 1 ELSE 0 END AS is_anomaly,
       CASE
           WHEN order_day = '2017-11-24'                                      THEN 'Black Friday 2017'
           WHEN z_score > 2.0 AND STRFTIME('%m-%d', order_day) = '11-25'     THEN 'Sat after Black Friday 2017'
           WHEN z_score > 2.0 AND STRFTIME('%m', order_day) = '11'           THEN 'November seasonal period'
           WHEN z_score > 2.0                                                  THEN 'Unexplained spike'
           ELSE 'Normal'
       END AS likely_cause
FROM scored
ORDER BY order_day
"""

SQL_PAYMENT_OUTLIERS = """
WITH ot AS (
    SELECT op.order_id, ROUND(SUM(op.payment_value), 2) AS order_total
    FROM order_payments op
    INNER JOIN orders o ON op.order_id = o.order_id
    WHERE o.order_status = 'delivered' AND op.payment_value > 0
    GROUP BY op.order_id
),
gs AS (
    SELECT AVG(order_total) AS mean_val,
           SQRT(AVG(order_total*order_total)-AVG(order_total)*AVG(order_total)) AS std_val
    FROM ot
),
flagged AS (
    SELECT ot.order_id, ot.order_total,
           ROUND(gs.mean_val, 2) AS mean_order_val,
           ROUND(gs.std_val, 2)  AS stddev_order_val,
           ROUND((ot.order_total-gs.mean_val)/gs.std_val, 2) AS z_score,
           ROUND(ot.order_total/gs.mean_val, 1)               AS ratio_to_mean
    FROM ot CROSS JOIN gs
    WHERE ot.order_total > gs.mean_val + 3.0*gs.std_val
),
primary_cat AS (
    SELECT f.order_id,
           COALESCE(ct.product_category_name_english, 'uncategorised') AS primary_category,
           ROW_NUMBER() OVER (PARTITION BY f.order_id ORDER BY oi.price+oi.freight_value DESC) AS rn
    FROM flagged f
    LEFT JOIN order_items oi ON f.order_id = oi.order_id
    LEFT JOIN products p ON oi.product_id = p.product_id
    LEFT JOIN category_translation ct ON p.product_category_name = ct.product_category_name
)
SELECT f.order_id, f.order_total, f.mean_order_val, f.stddev_order_val,
       f.z_score, f.ratio_to_mean,
       o.order_purchase_timestamp, pc.primary_category
FROM flagged f
INNER JOIN orders o ON f.order_id = o.order_id
INNER JOIN primary_cat pc ON f.order_id = pc.order_id
WHERE pc.rn = 1
ORDER BY f.order_total DESC
"""

SQL_DELIVERY_REVIEW = """
WITH or2 AS (
    SELECT order_id, ROUND(AVG(CAST(review_score AS REAL)), 4) AS avg_review_score
    FROM order_reviews GROUP BY order_id
),
base AS (
    SELECT o.order_id, or2.avg_review_score,
           CAST(JULIANDAY(o.order_delivered_customer_date)
                -JULIANDAY(o.order_purchase_timestamp) AS INTEGER) AS delivery_days
    FROM orders o
    INNER JOIN or2 ON o.order_id = or2.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_purchase_timestamp IS NOT NULL
),
bucketed AS (
    SELECT order_id, avg_review_score, delivery_days,
           CASE WHEN delivery_days<=7  THEN '0-7 days'
                WHEN delivery_days<=14 THEN '8-14 days'
                WHEN delivery_days<=21 THEN '15-21 days'
                WHEN delivery_days<=30 THEN '22-30 days'
                WHEN delivery_days<=45 THEN '31-45 days'
                WHEN delivery_days<=60 THEN '46-60 days'
                ELSE '60+ days' END AS delivery_bucket,
           CASE WHEN delivery_days<=7  THEN 1 WHEN delivery_days<=14 THEN 2
                WHEN delivery_days<=21 THEN 3 WHEN delivery_days<=30 THEN 4
                WHEN delivery_days<=45 THEN 5 WHEN delivery_days<=60 THEN 6
                ELSE 7 END AS bucket_order
    FROM base
)
SELECT delivery_bucket,
       COUNT(*) AS order_cnt,
       ROUND(AVG(avg_review_score), 3) AS mean_review_score
FROM bucketed
GROUP BY delivery_bucket, bucket_order
ORDER BY bucket_order
"""

SQL_REVIEW_STATS = """
WITH or2 AS (
    SELECT order_id, AVG(CAST(review_score AS REAL)) AS avg_score
    FROM order_reviews GROUP BY order_id
),
del AS (
    SELECT o.order_id,
           CAST(JULIANDAY(o.order_delivered_customer_date)
                -JULIANDAY(o.order_purchase_timestamp) AS INTEGER) AS delivery_days,
           CASE WHEN JULIANDAY(o.order_delivered_customer_date)
                     > JULIANDAY(o.order_estimated_delivery_date) THEN 1 ELSE 0 END AS is_late
    FROM orders o
    WHERE o.order_status = 'delivered'
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_purchase_timestamp IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
),
joined AS (
    SELECT d.delivery_days, d.is_late, r.avg_score
    FROM del d INNER JOIN or2 r ON d.order_id = r.order_id
),
stats AS (
    SELECT COUNT(*) AS n,
           AVG(CAST(delivery_days AS REAL)) AS mx,
           AVG(avg_score) AS my,
           AVG(CAST(delivery_days AS REAL)*avg_score) AS mxy,
           AVG(CAST(delivery_days AS REAL)*CAST(delivery_days AS REAL)) AS mx2,
           AVG(avg_score*avg_score) AS my2
    FROM joined
)
SELECT s.n AS review_order_pairs,
       ROUND((s.mxy-s.mx*s.my)
             /(SQRT(s.mx2-s.mx*s.mx)*SQRT(s.my2-s.my*s.my)), 4) AS pearson_r,
       ROUND((SELECT AVG(j.avg_score) FROM joined j WHERE j.is_late=0), 3) AS mean_score_ontime,
       ROUND((SELECT AVG(j.avg_score) FROM joined j WHERE j.is_late=1), 3) AS mean_score_late
FROM stats s
"""

# ---------------------------------------------------------------------------
# Colours / theme
# ---------------------------------------------------------------------------
BLUE   = "#1f6feb"
ORANGE = "#f78166"
GREEN  = "#3fb950"
GREY   = "#8b949e"
TMPL   = "plotly_white"

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    banner = _PROJECT_ROOT / "img" / "banner.png"
    if banner.exists():
        st.image(str(banner), use_container_width=True)
    st.markdown("## Olist BI Dashboard")
    st.markdown(
        "End-to-end analytics on the "
        "[Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) "
        "dataset (Sep 2016 - Oct 2018)."
    )
    st.markdown("---")
    page = st.radio(
        "Section",
        options=["Revenue", "Retention", "Anomalies"],
        label_visibility="collapsed",
    )
    st.markdown("---")
    st.caption("Built with Streamlit  |  Data: CC BY-NC-SA 4.0")

# ===========================================================================
# PAGE: REVENUE
# ===========================================================================
if page == "Revenue":
    st.title("Revenue Analytics")
    st.markdown(
        "All figures use **delivered orders** with `payment_value > 0`. "
        "Delivered revenue ends August 2018."
    )

    with st.spinner("Loading..."):
        df_aov     = _require(query(SQL_OVERALL_AOV),    "overall_aov")
        df_monthly = _require(query(SQL_MONTHLY_REVENUE), "monthly_revenue")

    df_monthly = df_monthly.sort_values("order_month").reset_index(drop=True)
    df_monthly["prev_rev"]      = df_monthly["monthly_revenue"].shift(1)
    df_monthly["mom_growth_pct"] = (
        (df_monthly["monthly_revenue"] - df_monthly["prev_rev"])
        / df_monthly["prev_rev"] * 100
    ).round(2)

    total_rev    = float(df_aov["total_revenue"].iloc[0])
    total_orders = int(df_aov["total_orders"].iloc[0])
    overall_aov  = float(df_aov["overall_aov"].iloc[0])

    jan17 = df_monthly.loc[df_monthly["order_month"] == "2017-01", "monthly_revenue"]
    nov17 = df_monthly.loc[df_monthly["order_month"] == "2017-11", "monthly_revenue"]
    growth_ratio = (
        f"{round(float(nov17.iloc[0]) / float(jan17.iloc[0]), 1)}x"
        if not jan17.empty and not nov17.empty else "—"
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Revenue",        f"R$ {total_rev:,.0f}")
    c2.metric("Delivered Orders",     f"{total_orders:,}")
    c3.metric("Overall AOV",          f"R$ {overall_aov:,.2f}")
    c4.metric("Jan to Nov 2017 Growth", growth_ratio)

    st.markdown("---")
    st.subheader("Monthly Revenue and Month-over-Month Growth")

    fig_rev = make_subplots(specs=[[{"secondary_y": True}]])
    fig_rev.add_trace(go.Bar(
        x=df_monthly["order_month"], y=df_monthly["monthly_revenue"],
        name="Monthly Revenue (R$)", marker_color=BLUE, opacity=0.85,
    ), secondary_y=False)
    mom = df_monthly.dropna(subset=["mom_growth_pct"])
    fig_rev.add_trace(go.Scatter(
        x=mom["order_month"], y=mom["mom_growth_pct"],
        name="MoM Growth %", mode="lines+markers",
        line=dict(color=ORANGE, width=2), marker=dict(size=6),
    ), secondary_y=True)
    fig_rev.update_layout(
        template=TMPL, height=420, margin=dict(t=40), hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig_rev.update_yaxes(title_text="Revenue (R$)", secondary_y=False)
    fig_rev.update_yaxes(title_text="MoM Growth (%)", secondary_y=True)
    st.plotly_chart(fig_rev, use_container_width=True)

    st.subheader("Average Order Value Over Time")
    df_maov = _require(query(SQL_MONTHLY_AOV), "monthly_aov")
    fig_aov = px.line(df_maov, x="order_month", y="avg_order_value", markers=True,
                      labels={"order_month": "Month", "avg_order_value": "AOV (R$)"},
                      template=TMPL, color_discrete_sequence=[GREEN])
    fig_aov.update_layout(height=360, margin=dict(t=30))
    fig_aov.add_hline(y=overall_aov, line_dash="dash", line_color=GREY,
                      annotation_text=f"Overall AOV R${overall_aov:.2f}",
                      annotation_position="top right")
    st.plotly_chart(fig_aov, use_container_width=True)

    st.markdown("---")
    col_cat, col_state = st.columns(2)

    with col_cat:
        st.subheader("Revenue by Category (Top 15)")
        df_cat = _require(query(SQL_CATEGORY_REVENUE), "category_revenue").head(15)
        fig_cat = px.bar(
            df_cat.sort_values("total_revenue"),
            x="total_revenue", y="category_en", orientation="h",
            text="revenue_share_pct",
            labels={"total_revenue": "Revenue (R$)", "category_en": "Category"},
            template=TMPL, color_discrete_sequence=[BLUE],
        )
        fig_cat.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_cat.update_layout(height=480, margin=dict(t=20, r=60))
        st.plotly_chart(fig_cat, use_container_width=True)

    with col_state:
        st.subheader("Revenue by Customer State")
        df_state = _require(query(SQL_STATE_REVENUE), "state_revenue")
        top_n = st.slider("Show top N states", 5, 27, 10, key="state_slider")
        fig_state = px.bar(
            df_state.head(top_n).sort_values("total_revenue"),
            x="total_revenue", y="customer_state", orientation="h",
            text="revenue_share_pct",
            hover_data={"order_cnt": True, "avg_order_value": True},
            labels={"total_revenue": "Revenue (R$)", "customer_state": "State",
                    "order_cnt": "Orders", "avg_order_value": "AOV (R$)"},
            template=TMPL, color_discrete_sequence=[ORANGE],
        )
        fig_state.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_state.update_layout(height=480, margin=dict(t=20, r=60))
        st.plotly_chart(fig_state, use_container_width=True)

    with st.expander("Raw monthly data"):
        st.dataframe(
            df_monthly[["order_month", "monthly_revenue", "order_cnt", "mom_growth_pct"]].rename(
                columns={"order_month": "Month", "monthly_revenue": "Revenue (R$)",
                         "order_cnt": "Orders", "mom_growth_pct": "MoM Growth %"}
            ),
            use_container_width=True, hide_index=True,
        )

# ===========================================================================
# PAGE: RETENTION
# ===========================================================================
elif page == "Retention":
    st.title("Customer Retention")
    st.markdown(
        "Return rates use **follow-up-restricted denominators** — only customers "
        "with sufficient time remaining in the dataset are included in each window."
    )

    with st.spinner("Loading..."):
        df_rates     = _require(query(SQL_RETURN_RATES),        "return_rates")
        df_ret_state = _require(query(SQL_RETENTION_BY_STATE),  "retention_by_state")
        df_buckets   = _require(query(SQL_TIME_BUCKETS),        "time_buckets")
        df_cohort    = _require(query(SQL_COHORT_RETENTION),    "cohort_retention")

    r = df_rates.iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("30-day Return Rate",   f"{float(r['return_rate_30d_pct']):.2f}%",
              help=f"{int(r['returned_30d']):,} of {int(r['obs_30d']):,} customers")
    c2.metric("90-day Return Rate",   f"{float(r['return_rate_90d_pct']):.2f}%",
              help=f"{int(r['returned_90d']):,} of {int(r['obs_90d']):,} customers")
    c3.metric("All-time Repeat Rate", f"{float(r['distinct_day_rate_pct']):.2f}%",
              help=f"{int(r['distinct_day_repeaters']):,} of {int(r['total_delivered_customers']):,}")
    c4.metric("Total Delivered Customers", f"{int(r['total_delivered_customers']):,}")

    st.markdown("---")
    col_l, col_r = st.columns(2)

    with col_l:
        st.subheader("Return Rate Comparison")
        rate_df = pd.DataFrame({
            "Window": ["30-day", "90-day", "All-time"],
            "Rate (%)": [float(r["return_rate_30d_pct"]),
                         float(r["return_rate_90d_pct"]),
                         float(r["distinct_day_rate_pct"])],
        })
        fig_r = px.bar(rate_df, x="Window", y="Rate (%)", text="Rate (%)",
                       color="Window",
                       color_discrete_sequence=[BLUE, ORANGE, GREEN],
                       template=TMPL)
        fig_r.update_traces(texttemplate="%{text:.2f}%", textposition="outside")
        fig_r.update_layout(showlegend=False, height=380, margin=dict(t=30),
                            yaxis=dict(range=[0, max(rate_df["Rate (%)"])*1.4]))
        st.plotly_chart(fig_r, use_container_width=True)

    with col_r:
        st.subheader("Time to Second Order")
        fig_b = px.bar(df_buckets, x="day_bucket", y="pct_of_repeats",
                       text="pct_of_repeats",
                       labels={"day_bucket": "Days", "pct_of_repeats": "% of Repeat Buyers"},
                       template=TMPL, color_discrete_sequence=[ORANGE])
        fig_b.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig_b.update_layout(height=380, margin=dict(t=30))
        st.plotly_chart(fig_b, use_container_width=True)

    st.markdown("---")
    st.subheader("90-Day Return Rate by State (min 100 customers)")

    def wilson_ci(k: int, n: int, z: float = 1.96):
        if n == 0: return 0.0, 0.0
        p = k / n
        c = (p + z**2/(2*n)) / (1 + z**2/n)
        m = (z * np.sqrt(p*(1-p)/n + z**2/(4*n**2))) / (1 + z**2/n)
        return max(0.0, c-m)*100, (c+m)*100

    df_ret_state["ci_low"]  = df_ret_state.apply(lambda row: wilson_ci(int(row["returned_90d"]), int(row["total_customers"]))[0], axis=1)
    df_ret_state["ci_high"] = df_ret_state.apply(lambda row: wilson_ci(int(row["returned_90d"]), int(row["total_customers"]))[1], axis=1)
    df_ret_state["err_lo"]  = df_ret_state["return_rate_90d_pct"] - df_ret_state["ci_low"]
    df_ret_state["err_hi"]  = df_ret_state["ci_high"] - df_ret_state["return_rate_90d_pct"]

    nat = float(r["return_rate_90d_pct"])
    fig_sr = go.Figure()
    fig_sr.add_trace(go.Bar(
        x=df_ret_state["customer_state"], y=df_ret_state["return_rate_90d_pct"],
        error_y=dict(type="data", symmetric=False,
                     array=df_ret_state["err_hi"].tolist(),
                     arrayminus=df_ret_state["err_lo"].tolist()),
        marker_color=BLUE, name="90-day Rate",
        hovertemplate="<b>%{x}</b><br>Rate: %{y:.2f}%<br>Customers: %{customdata[0]:,}<extra></extra>",
        customdata=df_ret_state[["total_customers"]].values,
    ))
    fig_sr.add_hline(y=nat, line_dash="dash", line_color=ORANGE,
                     annotation_text=f"National 90d rate {nat:.2f}%",
                     annotation_position="top right")
    fig_sr.update_layout(template=TMPL, xaxis_title="State",
                         yaxis_title="90-day Return Rate (%)", height=420, margin=dict(t=30))
    st.plotly_chart(fig_sr, use_container_width=True)
    st.caption("Error bars are 95% Wilson confidence intervals. No state differs significantly after Bonferroni correction.")

    st.markdown("---")
    st.subheader("Cohort Retention Heatmap")
    st.markdown("Month age = calendar-month difference. Cohorts with size < 50 excluded. 2018-08 dropped (month 0 only).")

    df_cf = df_cohort[(df_cohort["tiny_cohort_flag"] == 0) & (df_cohort["cohort_month"] < "2018-08")]
    pivot = df_cf.pivot(index="cohort_month", columns="month_age", values="retention_pct")
    if 0 in pivot.columns:
        pivot = pivot.drop(columns=[0])

    fig_hm = px.imshow(pivot, color_continuous_scale="Blues", zmin=0, zmax=10,
                       labels=dict(x="Month Age", y="Cohort", color="Retention %"),
                       aspect="auto", template=TMPL, text_auto=".1f")
    fig_hm.update_coloraxes(colorbar_title="Ret %")
    fig_hm.update_layout(height=520, margin=dict(t=30))
    st.plotly_chart(fig_hm, use_container_width=True)

    avg_m1 = df_cf.loc[df_cf["month_age"] == 1, "retention_pct"].mean()
    st.info(f"Average month-1 retention across 19 observed mature cohorts: **{avg_m1:.2f}%**")

# ===========================================================================
# PAGE: ANOMALIES
# ===========================================================================
else:
    st.title("Anomaly Detection")
    st.markdown(
        "Three anomaly types: **daily revenue spikes**, **high-value payment outliers**, "
        "and **delivery time outliers**. All thresholds are data-driven (mean +/- 3sd or Z > 2)."
    )

    with st.spinner("Loading..."):
        df_daily   = _require(query(SQL_DAILY_REVENUE),    "daily_revenue")
        df_pay     = _require(query(SQL_PAYMENT_OUTLIERS), "payment_outliers")
        df_del_rev = _require(query(SQL_DELIVERY_REVIEW),  "delivery_review")
        df_rs      = _require(query(SQL_REVIEW_STATS),     "review_stats")

    n_spikes  = int(df_daily["is_anomaly"].sum())
    n_pay_out = len(df_pay)
    rs        = df_rs.iloc[0]
    pearson_r = float(rs["pearson_r"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Revenue Z-score Spikes",      str(n_spikes),    help="Z > 2.0 from 2017-01-05")
    c2.metric("Payment Outliers",            f"{n_pay_out:,}", help="Orders > mean + 3 sd")
    c3.metric("Pearson r (delivery/review)", f"{pearson_r:.4f}",
              help=f"n = {int(rs['review_order_pairs']):,} order-review pairs")
    c4.metric("On-time vs Late Review",
              f"{float(rs['mean_score_ontime']):.2f} vs {float(rs['mean_score_late']):.2f}",
              help="Mean review score: on-time vs late orders")

    st.markdown("---")
    st.subheader("Daily Revenue - Z-score Spikes")

    df_daily["order_day"] = pd.to_datetime(df_daily["order_day"])
    df_daily = df_daily.sort_values("order_day")
    df_daily["rolling_med"]  = df_daily["daily_revenue"].rolling(7, center=True, min_periods=1).median()
    df_daily["median_ratio"] = df_daily["daily_revenue"] / df_daily["rolling_med"]
    df_daily["is_low"]       = df_daily["median_ratio"] < 0.5

    fig_d = go.Figure()
    normal = df_daily[df_daily["is_anomaly"] == 0]
    fig_d.add_trace(go.Scatter(x=normal["order_day"], y=normal["daily_revenue"],
                               mode="lines", name="Daily Revenue",
                               line=dict(color=BLUE, width=1.5)))
    spikes = df_daily[df_daily["is_anomaly"] == 1]
    fig_d.add_trace(go.Scatter(x=spikes["order_day"], y=spikes["daily_revenue"],
                               mode="markers", name="Z-score Spike (z>2)",
                               marker=dict(color=ORANGE, size=10, symbol="diamond"),
                               hovertemplate="<b>%{x|%Y-%m-%d}</b><br>R$%{y:,.0f}<br>%{customdata}<extra></extra>",
                               customdata=spikes["likely_cause"].values))
    lows = df_daily[df_daily["is_low"]]
    fig_d.add_trace(go.Scatter(x=lows["order_day"], y=lows["daily_revenue"],
                               mode="markers", name="Rolling-median Low (<0.5)",
                               marker=dict(color=GREY, size=8, symbol="circle-open")))
    mean_rev = float(df_daily["mean_daily_rev"].iloc[0])
    fig_d.add_hline(y=mean_rev, line_dash="dot", line_color=GREY,
                    annotation_text=f"Mean R${mean_rev:,.0f}", annotation_position="top left")
    fig_d.update_layout(template=TMPL, height=440, margin=dict(t=30),
                        xaxis_title="Date", yaxis_title="Revenue (R$)", hovermode="x unified",
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    st.plotly_chart(fig_d, use_container_width=True)

    with st.expander("Anomaly days detail"):
        st.dataframe(
            df_daily[df_daily["is_anomaly"] == 1][["order_day", "daily_revenue", "z_score", "likely_cause"]].rename(
                columns={"order_day": "Date", "daily_revenue": "Revenue (R$)",
                         "z_score": "Z-score", "likely_cause": "Likely Cause"}
            ),
            use_container_width=True, hide_index=True,
        )

    st.markdown("---")
    st.subheader("High-Value Payment Outliers")

    col_p1, col_p2 = st.columns([2, 1])
    with col_p1:
        fig_p = px.histogram(df_pay, x="order_total", nbins=40,
                             labels={"order_total": "Order Total (R$)"},
                             template=TMPL, color_discrete_sequence=[BLUE])
        threshold = float(df_pay["mean_order_val"].iloc[0]) + 3*float(df_pay["stddev_order_val"].iloc[0])
        fig_p.add_vline(x=float(df_pay["mean_order_val"].iloc[0]),
                        line_dash="dash", line_color=GREY,
                        annotation_text="Mean", annotation_position="top right")
        fig_p.add_vline(x=threshold, line_dash="dot", line_color=ORANGE,
                        annotation_text="Mean+3sd threshold", annotation_position="top right")
        fig_p.update_layout(height=360, margin=dict(t=30))
        st.plotly_chart(fig_p, use_container_width=True)

    with col_p2:
        st.metric("Outlier Orders",  f"{n_pay_out:,}")
        st.metric("Threshold",       f"R$ {threshold:,.0f}")
        st.metric("Top Outlier",     f"R$ {df_pay['order_total'].max():,.0f}")
        st.metric("Top Category",    df_pay["primary_category"].value_counts().index[0])

    with st.expander("Top 20 outlier orders"):
        st.dataframe(
            df_pay.head(20)[["order_id", "order_total", "z_score", "ratio_to_mean",
                              "primary_category", "order_purchase_timestamp"]].rename(
                columns={"order_id": "Order ID", "order_total": "Total (R$)",
                         "z_score": "Z-score", "ratio_to_mean": "x Mean",
                         "primary_category": "Category",
                         "order_purchase_timestamp": "Purchase Date"}
            ),
            use_container_width=True, hide_index=True,
        )

    st.markdown("---")
    st.subheader("Delivery Time vs Review Score (Observational Association)")

    fig_dr = make_subplots(specs=[[{"secondary_y": True}]])
    fig_dr.add_trace(go.Bar(x=df_del_rev["delivery_bucket"], y=df_del_rev["mean_review_score"],
                            name="Mean Review Score", marker_color=BLUE, opacity=0.85),
                     secondary_y=False)
    fig_dr.add_trace(go.Scatter(x=df_del_rev["delivery_bucket"], y=df_del_rev["order_cnt"],
                                name="Order Count", mode="lines+markers",
                                line=dict(color=ORANGE, width=2), marker=dict(size=7)),
                     secondary_y=True)
    fig_dr.update_layout(template=TMPL, height=400, margin=dict(t=30), hovermode="x unified",
                         legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    fig_dr.update_yaxes(title_text="Mean Review Score (1-5)", secondary_y=False, range=[0, 5.5])
    fig_dr.update_yaxes(title_text="Order Count", secondary_y=True)
    fig_dr.update_xaxes(title_text="Delivery Time Bucket")
    st.plotly_chart(fig_dr, use_container_width=True)

    st.info(
        f"Pearson r = {pearson_r:.4f} across {int(rs['review_order_pairs']):,} order-review pairs. "
        f"On-time mean: {float(rs['mean_score_ontime']):.3f} | "
        f"Late mean: {float(rs['mean_score_late']):.3f}. "
        "Observational association only, not a causal estimate."
    )

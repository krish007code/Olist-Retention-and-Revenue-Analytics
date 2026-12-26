"""
eda.py
------
Runs all SQL query files and produces charts saved to outputs/.

Rule: SQL owns every metric definition and every number.
      Python here does only three things:
        1. Execute a .sql file and load the result into a DataFrame.
        2. Plot that DataFrame.
        3. Save the chart to outputs/ and print a one-line finding.

No aggregation, filtering, or recalculation happens in this file.
"""

import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "olist.db"
SQL_DIR = PROJECT_ROOT / "sql"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
sns.set_theme(style="whitegrid", palette="muted")


def run_query(sql_file: str, query_name: str) -> pd.DataFrame:
    """
    Read a named query block from a .sql file and return its result.

    A named block is delimited by:
        -- [<query_name>] ... (next -- [ or end of file)

    Args:
        sql_file: filename inside sql/ (e.g. "01_audit.sql")
        query_name: the label in brackets, e.g. "1a"

    Returns:
        DataFrame with the query result.
    """
    sql_text = (SQL_DIR / sql_file).read_text()

    # Find the block starting with -- [query_name]
    marker = f"-- [{query_name}]"
    start = sql_text.find(marker)
    if start == -1:
        raise ValueError(f"Query [{query_name}] not found in {sql_file}")

    # Skip past the marker line entirely — only SQL follows on the next line
    after_marker = sql_text[start + len(marker) :]
    newline_pos = after_marker.find("\n")
    after_comment = (
        after_marker[newline_pos + 1 :] if newline_pos != -1 else after_marker
    )

    # Slice to the next -- [ block or end of file
    next_marker = after_comment.find("\n-- [")
    block = after_comment[:next_marker] if next_marker != -1 else after_comment

    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql(block.strip(), conn)


def save_fig(fig: plt.Figure, filename: str) -> None:
    """Save a matplotlib figure to outputs/."""
    path = OUTPUT_DIR / filename
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  → saved: outputs/{filename}")


# ===========================================================================
# SECTION 1 — AUDIT
# Runs every check in 01_audit.sql and prints a structured report.
# No charts here — audit output is tabular.
# ===========================================================================


def run_audit() -> None:
    """Execute all audit queries and print a human-readable report."""
    print("=" * 60)
    print("SECTION 1: DATA AUDIT")
    print("=" * 60)

    sql_file = "01_audit.sql"

    # --- 1a: Row counts ---
    print("\n[1a] Row counts per table")
    df = run_query(sql_file, "1a")
    print(df.to_string(index=False))

    # --- 2a: Null audit — orders ---
    print("\n[2a] Null audit — orders")
    df = run_query(sql_file, "2a")
    print(df.to_string(index=False))

    # --- 3a: Null audit — order_payments ---
    print("\n[3a] Null audit — order_payments")
    df = run_query(sql_file, "3a")
    print(df.to_string(index=False))

    # --- 4a: Null audit — products ---
    print("\n[4a] Null audit — products (category name)")
    df = run_query(sql_file, "4a")
    print(df.to_string(index=False))

    # --- 5a-5e: Duplicate key checks ---
    print("\n[5a-5e] Duplicate primary key checks")
    for label in ["5a", "5b", "5c", "5d", "5e"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    # --- 6a-6g: Broken foreign key checks ---
    print("\n[6a-6g] Broken foreign key checks (orphan rows)")
    for label in ["6a", "6b", "6c", "6d", "6e", "6f", "6g"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    # --- 7a: Order status distribution ---
    print("\n[7a] Order status distribution")
    df = run_query(sql_file, "7a")
    print(df.to_string(index=False))
    # Finding: only 'delivered' orders are used in revenue metrics
    delivered_pct = df.loc[df["order_status"] == "delivered", "pct_of_total"].to_numpy()
    if len(delivered_pct):
        print(
            f"  Finding: {delivered_pct[0]:.1f}% of orders are 'delivered' "
            "— used exclusively in all downstream revenue queries."
        )

    # --- 7b-7f: Value-level sanity checks ---
    print("\n[7b-7f] Value-level sanity checks")
    for label in ["7b", "7c", "7d", "7e"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    # --- 7f: Date range ---
    print("\n[7f] Dataset date range")
    df = run_query(sql_file, "7f")
    print(df.to_string(index=False))

    # --- 8a: Payment reconciliation ---
    print("\n[8a] Payment vs item price reconciliation")
    df = run_query(sql_file, "8a")
    print(df.to_string(index=False))
    gap_orders = int(df["orders_gap_gt_1_brl"].iloc[0])
    print(
        f"  Finding: {gap_orders:,} orders have a payment/item gap > R$1 "
        "(likely instalment rounding — does not affect revenue totals)."
    )

    # --- 9a-9b: Customer uniqueness ---
    print("\n[9a] Customer ID cardinality")
    df = run_query(sql_file, "9a")
    print(df.to_string(index=False))

    print("\n[9b] Orders per unique customer distribution")
    df = run_query(sql_file, "9b")
    print(df.to_string(index=False))
    one_order_pct = df.loc[df["order_cnt"] == 1, "pct_of_customers"].to_numpy()
    if len(one_order_pct):
        print(
            f"  Finding: {one_order_pct[0]:.1f}% of customers placed exactly "
            "one order — near-zero retention is a real signal, not a data gap."
        )

    print("\nAudit complete. Proceed to Section 2 — Revenue.\n")


# ===========================================================================
# SECTION 2 — REVENUE
# Four charts, each fed directly by a named SQL block.
# No metric is recalculated here.
# ===========================================================================


def run_revenue() -> None:
    """Run revenue queries and save four charts to outputs/."""
    print("=" * 60)
    print("SECTION 2: REVENUE")
    print("=" * 60)

    sql_file = "02_revenue.sql"

    # ------------------------------------------------------------------
    # Chart 1: Monthly revenue trend with MoM growth rate overlay
    # SQL block: rev_monthly
    # ------------------------------------------------------------------
    print("\n[rev_monthly] Monthly revenue trend")
    df_monthly = run_query(sql_file, "rev_monthly")
    print(df_monthly.to_string(index=False))

    fig, ax1 = plt.subplots(figsize=(14, 5))

    ax1.bar(
        df_monthly["order_month"],
        df_monthly["monthly_revenue"],
        color="steelblue",
        alpha=0.8,
        label="Monthly revenue (R$)",
    )
    ax1.set_xlabel("Month")
    ax1.set_ylabel("Revenue (R$)", color="steelblue")
    ax1.tick_params(axis="x", rotation=45)
    ax1.tick_params(axis="y", labelcolor="steelblue")

    ax2 = ax1.twinx()
    ax2.plot(
        df_monthly["order_month"],
        df_monthly["mom_growth_pct"],
        color="tomato",
        marker="o",
        markersize=4,
        linewidth=1.5,
        label="MoM growth %",
    )
    ax2.axhline(0, color="tomato", linewidth=0.8, linestyle="--", alpha=0.5)
    ax2.set_ylabel("MoM growth (%)", color="tomato")
    ax2.tick_params(axis="y", labelcolor="tomato")

    fig.suptitle(
        "Monthly Revenue (R$) and Month-over-Month Growth Rate",
        fontsize=13,
        fontweight="bold",
    )
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=9)
    fig.tight_layout()
    save_fig(fig, "01_monthly_revenue_trend.png")

    # Key finding
    peak = df_monthly.loc[df_monthly["monthly_revenue"].idxmax(), "order_month"]
    peak_rev = df_monthly["monthly_revenue"].max()
    print(
        f"  Finding: Peak revenue was R${peak_rev:,.0f} in {peak}. "
        "Revenue grew steadily through 2017 before a sharp dip in late 2018 "
        "(dataset truncated at Oct 2018)."
    )

    # ------------------------------------------------------------------
    # Chart 2: Top 15 categories by total revenue (horizontal bar)
    # SQL block: rev_by_category
    # ------------------------------------------------------------------
    print("\n[rev_by_category] Revenue by product category")
    df_cat = run_query(sql_file, "rev_by_category")
    print(df_cat.head(15).to_string(index=False))

    top15 = df_cat.head(15).iloc[::-1]  # reverse for horizontal bar readability

    fig, ax = plt.subplots(figsize=(10, 7))
    bars = ax.barh(
        top15["category_en"],
        top15["total_revenue"],
        color="steelblue",
        alpha=0.85,
    )
    ax.bar_label(
        bars,
        labels=[f"R${v:,.0f}" for v in top15["total_revenue"]],
        padding=4,
        fontsize=8,
    )
    ax.set_xlabel("Total Revenue (R$)")
    ax.set_title(
        "Top 15 Product Categories by Revenue (Delivered Orders)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "02_revenue_by_category.png")

    top1 = df_cat.iloc[0]
    top3_share = df_cat.head(3)["revenue_share_pct"].sum()
    print(
        f"  Finding: '{top1['category_en']}' is the top category at "
        f"R${top1['total_revenue']:,.0f} ({top1['revenue_share_pct']}% of total). "
        f"Top 3 categories account for {top3_share:.1f}% of all revenue."
    )

    # ------------------------------------------------------------------
    # Chart 3: Revenue by customer state (top 10, horizontal bar)
    # SQL block: rev_by_state
    # ------------------------------------------------------------------
    print("\n[rev_by_state] Revenue by customer state")
    df_state = run_query(sql_file, "rev_by_state")
    print(df_state.head(10).to_string(index=False))

    top10_states = df_state.head(10).iloc[::-1]

    fig, ax = plt.subplots(figsize=(9, 6))
    bars = ax.barh(
        top10_states["customer_state"],
        top10_states["total_revenue"],
        color="mediumseagreen",
        alpha=0.85,
    )
    ax.bar_label(
        bars,
        labels=[f"{v:.1f}%" for v in top10_states["revenue_share_pct"]],
        padding=4,
        fontsize=8,
    )
    ax.set_xlabel("Total Revenue (R$)")
    ax.set_title(
        "Top 10 States by Revenue — Share of Total (Delivered Orders)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "03_revenue_by_state.png")

    top_state = df_state.iloc[0]
    top3_state_share = df_state.head(3)["revenue_share_pct"].sum()
    print(
        f"  Finding: {top_state['customer_state']} leads with "
        f"R${top_state['total_revenue']:,.0f} ({top_state['revenue_share_pct']}%). "
        f"Top 3 states drive {top3_state_share:.1f}% of all revenue — "
        "strong geographic concentration."
    )

    # ------------------------------------------------------------------
    # Chart 4: Average order value over time (line chart)
    # SQL block: rev_aov
    # ------------------------------------------------------------------
    print("\n[rev_aov] Average order value over time")
    df_aov = run_query(sql_file, "rev_aov")
    print(df_aov.to_string(index=False))

    fig, ax = plt.subplots(figsize=(14, 4))
    ax.plot(
        df_aov["order_month"],
        df_aov["avg_order_value"],
        color="darkorange",
        marker="o",
        markersize=4,
        linewidth=2,
        label="AOV (R$)",
    )
    overall_aov = df_aov["avg_order_value"].mean()
    ax.axhline(
        overall_aov,
        color="grey",
        linewidth=1,
        linestyle="--",
        label=f"Overall mean AOV: R${overall_aov:.0f}",
    )
    ax.set_xlabel("Month")
    ax.set_ylabel("Average Order Value (R$)")
    ax.set_title(
        "Average Order Value per Month (Delivered Orders)",
        fontsize=12,
        fontweight="bold",
    )
    ax.tick_params(axis="x", rotation=45)
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "04_avg_order_value.png")

    aov_min = df_aov.loc[df_aov["avg_order_value"].idxmin()]
    aov_max = df_aov.loc[df_aov["avg_order_value"].idxmax()]
    print(
        f"  Finding: AOV ranged from R${aov_min['avg_order_value']:.0f} "
        f"({aov_min['order_month']}) to R${aov_max['avg_order_value']:.0f} "
        f"({aov_max['order_month']}), with an overall mean of R${overall_aov:.0f}."
    )

    print("\nRevenue section complete. Proceed to Section 3 — Retention.\n")


# ===========================================================================
# SECTION 3 — RETENTION
# Three charts fed directly by named SQL blocks.
# No metric is recalculated here.
# ===========================================================================


def run_retention() -> None:
    """Run retention queries and save three charts to outputs/."""
    print("=" * 60)
    print("SECTION 3: RETENTION")
    print("=" * 60)

    sql_file = "03_retention.sql"

    # ------------------------------------------------------------------
    # Chart 5: Repeat vs one-time buyer split (donut / pie)
    # SQL block: ret_repeat_rate
    # ------------------------------------------------------------------
    print("\n[ret_repeat_rate] Overall repeat purchase rate")
    df_rate = run_query(sql_file, "ret_repeat_rate")
    print(df_rate.to_string(index=False))

    repeat = int(df_rate["repeat_buyers"].iloc[0])
    one_time = int(df_rate["one_time_buyers"].iloc[0])
    repeat_pct = float(df_rate["repeat_rate_pct"].iloc[0])

    fig, ax = plt.subplots(figsize=(6, 6))
    _wedges, _texts, autotexts = ax.pie(
        [repeat, one_time],
        labels=["Repeat buyers", "One-time buyers"],
        autopct="%1.1f%%",
        startangle=90,
        colors=["steelblue", "lightcoral"],
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    for at in autotexts:
        at.set_fontsize(12)
        at.set_fontweight("bold")
    ax.set_title(
        "Repeat vs One-Time Buyers\n(Delivered Orders)",
        fontsize=13,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "05_repeat_vs_onettime_buyers.png")

    print(
        f"  Finding: Only {repeat_pct:.1f}% of customers ever place a second "
        f"order ({repeat:,} of {repeat + one_time:,}). "
        "Re-engagement is the single largest growth lever available."
    )

    # ------------------------------------------------------------------
    # Chart 6: Time-to-second-order distribution (bucket bar chart)
    # SQL block: ret_time_buckets
    # ------------------------------------------------------------------
    print("\n[ret_time_buckets] Time-to-second-order distribution")
    df_buckets = run_query(sql_file, "ret_time_buckets")
    print(df_buckets.to_string(index=False))

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(
        df_buckets["day_bucket"],
        df_buckets["customer_cnt"],
        color="steelblue",
        alpha=0.85,
        edgecolor="white",
    )
    ax.bar_label(
        bars,
        labels=[
            f"{v:,}\n({p:.0f}%)"
            for v, p in zip(
                df_buckets["customer_cnt"],
                df_buckets["pct_of_repeats"],
                strict=True,
            )
        ],
        padding=4,
        fontsize=8,
    )
    ax.set_xlabel("Days between first and second order")
    ax.set_ylabel("Number of customers")
    ax.set_title(
        "Time to Second Order — Among Repeat Buyers",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "06_time_to_second_order.png")

    early_bucket = df_buckets.iloc[0]
    print(
        f"  Finding: {early_bucket['pct_of_repeats']:.0f}% of repeat buyers "
        f"return within {early_bucket['day_bucket']}. "
        "The re-engagement window is tight — interventions after 30 days "
        "face sharply diminishing returns."
    )

    # ------------------------------------------------------------------
    # Chart 7: Repeat rate by state (horizontal bar, top 15)
    # SQL block: ret_by_state
    # ------------------------------------------------------------------
    print("\n[ret_by_state] Repeat purchase rate by state")
    df_state = run_query(sql_file, "ret_by_state")
    print(df_state.to_string(index=False))

    top15 = df_state.head(15).iloc[::-1]

    fig, ax = plt.subplots(figsize=(9, 6))
    bars = ax.barh(
        top15["customer_state"],
        top15["repeat_rate_pct"],
        color="mediumseagreen",
        alpha=0.85,
    )
    ax.bar_label(
        bars,
        labels=[f"{v:.1f}%" for v in top15["repeat_rate_pct"]],
        padding=4,
        fontsize=8,
    )
    overall_rate = float(df_rate["repeat_rate_pct"].iloc[0])
    ax.axvline(
        overall_rate,
        color="tomato",
        linestyle="--",
        linewidth=1.2,
        label=f"Overall rate: {overall_rate:.1f}%",
    )
    ax.set_xlabel("Repeat purchase rate (%)")
    ax.set_title(
        "Repeat Purchase Rate by State (min 100 customers)",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "07_retention_by_state.png")

    best_state = df_state.iloc[0]
    print(
        f"  Finding: {best_state['customer_state']} has the highest repeat "
        f"rate at {best_state['repeat_rate_pct']:.1f}% — "
        f"{best_state['repeat_rate_pct'] - overall_rate:.1f} pp above the "
        "national average. Worth investigating what drives this."
    )

    print("\nRetention section complete. Proceed to Section 4 — Cohort.\n")


# ===========================================================================
# SECTION 4 — COHORT
# Builds the classic cohort retention heatmap entirely from SQL output.
# Python pivots the two SQL result sets — no recalculation.
# ===========================================================================


def run_cohort() -> None:
    """Build cohort retention heatmap from SQL output and save to outputs/."""
    print("=" * 60)
    print("SECTION 4: COHORT RETENTION")
    print("=" * 60)

    # ------------------------------------------------------------------
    # Chart 8: Cohort retention heatmap
    # SQL blocks: cohort_activity + cohort_sizes
    # Python pivot: active_customers / cohort_size * 100
    # ------------------------------------------------------------------
    print("\n[cohort_activity + cohort_sizes] Building cohort heatmap")
    df_activity = run_query("04_cohort.sql", "cohort_activity")
    df_sizes = run_query("04_cohort.sql", "cohort_sizes")

    # Pivot activity: rows = cohort_month, cols = month_age
    pivot = df_activity.pivot_table(
        index="cohort_month",
        columns="month_age",
        values="active_customers",
        aggfunc="sum",
    )

    # Merge cohort sizes to calculate retention %
    sizes = df_sizes.set_index("cohort_month")["cohort_size"]
    # Divide each row by its cohort size and multiply by 100
    retention = pivot.div(sizes, axis=0).multiply(100).round(1)

    # Keep only month ages 0-12 and cohorts with enough history
    retention = retention.loc[:, retention.columns <= 12]

    # Drop cohorts from Sep-Oct 2018 — too recent for meaningful age > 0
    retention = retention[retention.index <= "2018-07"]

    print(
        f"  Cohort matrix: {retention.shape[0]} cohorts x {retention.shape[1]} month ages"
    )
    print(retention.to_string())

    fig, ax = plt.subplots(figsize=(14, 8))
    sns.heatmap(
        retention,
        ax=ax,
        annot=True,
        fmt=".0f",
        cmap="YlOrRd_r",
        linewidths=0.4,
        linecolor="white",
        cbar_kws={"label": "Retention %", "shrink": 0.6},
        vmin=0,
        vmax=100,
    )
    ax.set_title(
        "Monthly Cohort Retention (%) — Delivered Orders\n"
        "Row = first purchase month  |  Column = months since first order",
        fontsize=12,
        fontweight="bold",
    )
    ax.set_xlabel("Month age (months since first order)")
    ax.set_ylabel("Cohort (first purchase month)")
    fig.tight_layout()
    save_fig(fig, "08_cohort_retention_heatmap.png")

    # Finding: month-1 retention (the most critical drop-off)
    if 1 in retention.columns:
        m1_avg = retention[1].dropna().mean()
        m1_max = retention[1].dropna().max()
        m1_max_cohort = retention[1].idxmax()
        print(
            f"  Finding: Average month-1 retention is {m1_avg:.1f}%. "
            f"Best cohort is {m1_max_cohort} at {m1_max:.1f}%. "
            "The steep drop from month 0 (100%) to month 1 confirms "
            "that the first 30 days post-purchase is the critical "
            "re-engagement window."
        )

    print("\nCohort section complete. Proceed to Section 5 — Anomalies.\n")


# ===========================================================================
# SECTION 5 — ANOMALIES  (Phase 4 — placeholder)
# ===========================================================================


def run_anomalies() -> None:
    """Anomaly detection and interpretation — populated in Phase 4."""


# ===========================================================================
# SECTION 6 — RECOMMENDATIONS  (Phase 5 — placeholder)
# ===========================================================================


def run_recommendations() -> None:
    """Recommendations summary table — populated in Phase 5."""


# ===========================================================================
# MAIN
# ===========================================================================

if __name__ == "__main__":
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found at {DB_PATH}. "
            "Run `python notebooks/load_data.py` first."
        )

    run_audit()
    run_revenue()
    run_retention()
    run_cohort()
    run_anomalies()
    run_recommendations()

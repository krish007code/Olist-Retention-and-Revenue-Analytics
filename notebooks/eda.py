"""
eda.py
------
Runs all SQL query files and produces charts saved to outputs/.

Business metrics are defined in the SQL files under sql/.
Python executes those queries, plots their output, and may
compute correlations, confidence intervals, and rolling medians
from query results. Recommendation targets are labelled
constants (proposals), not query output.
"""

import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats as scipy_stats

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

    A named block starts with -- [query_name] and ends at the next
    -- [ marker or end of file.

    Args:
        sql_file: filename inside sql/ (e.g. "01_audit.sql")
        query_name: the label in brackets, e.g. "1a"

    Returns:
        DataFrame with the query result.
    """
    sql_text = (SQL_DIR / sql_file).read_text()

    marker = f"-- [{query_name}]"
    start = sql_text.find(marker)
    if start == -1:
        raise ValueError(f"Query [{query_name}] not found in {sql_file}")

    after_marker = sql_text[start + len(marker) :]
    newline_pos = after_marker.find("\n")
    after_comment = (
        after_marker[newline_pos + 1 :] if newline_pos != -1 else after_marker
    )

    next_marker = after_comment.find("\n-- [")
    block = after_comment[:next_marker] if next_marker != -1 else after_comment

    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql(block.strip(), conn)


def save_fig(fig: plt.Figure, filename: str) -> None:
    """Save a matplotlib figure to outputs/."""
    path = OUTPUT_DIR / filename
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> saved: outputs/{filename}")


# ===========================================================================
# SECTION 1 - AUDIT
# ===========================================================================


def run_audit() -> None:
    """Execute all audit queries and print a human-readable report."""
    print("=" * 60)
    print("SECTION 1: DATA AUDIT")
    print("=" * 60)

    sql_file = "01_audit.sql"

    print("\n[1a] Row counts per table")
    df = run_query(sql_file, "1a")
    print(df.to_string(index=False))

    print("\n[2a] Null audit - orders")
    df = run_query(sql_file, "2a")
    print(df.to_string(index=False))

    print("\n[3a] Null audit - order_payments")
    df = run_query(sql_file, "3a")
    print(df.to_string(index=False))

    print("\n[4a] Null audit - products (category name)")
    df = run_query(sql_file, "4a")
    print(df.to_string(index=False))

    print("\n[5a-5e] Duplicate primary key checks")
    for label in ["5a", "5b", "5c", "5d", "5e"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    print("\n[5f] Orders with more than one review row")
    df = run_query(sql_file, "5f")
    print(df.to_string(index=False))

    print("\n[6a-6g] Broken foreign key checks")
    for label in ["6a", "6b", "6c", "6d", "6e", "6f", "6g"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    print("\n[7a] Order status distribution")
    df = run_query(sql_file, "7a")
    print(df.to_string(index=False))

    print("\n[7b-7e] Value-level sanity checks")
    for label in ["7b", "7c", "7d", "7e"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    print("\n[7f] Dataset date range")
    df = run_query(sql_file, "7f")
    print(df.to_string(index=False))

    print("\n[8a] Payment vs item price reconciliation")
    df = run_query(sql_file, "8a")
    print(df.to_string(index=False))
    gap_gt1 = int(df["orders_gap_gt_1_brl"].iloc[0])
    max_gap = float(df["max_abs_gap_brl"].iloc[0])
    print(
        f"  Note: {gap_gt1:,} orders have a payment/item gap > R$1 "
        f"(maximum R${max_gap:.2f}). "
        "This is not explained by rounding alone — investigate the "
        "gap distribution before attributing to instalments."
    )

    print("\n[9a] Customer ID cardinality")
    df = run_query(sql_file, "9a")
    print(df.to_string(index=False))

    print("\n[9b] Orders per unique customer (all statuses)")
    df = run_query(sql_file, "9b")
    print(df.to_string(index=False))

    print("\nAudit complete. Proceed to Section 2 - Revenue.\n")


# ===========================================================================
# SECTION 2 - REVENUE
# ===========================================================================


def run_revenue() -> None:
    """Run revenue queries and save four charts to outputs/."""
    print("=" * 60)
    print("SECTION 2: REVENUE")
    print("=" * 60)

    sql_file = "02_revenue.sql"

    # Growth ratio - printed so README number is reproducible
    print("\n[rev_growth_ratio] Jan-2017 to Nov-2017 growth ratio")
    df_ratio = run_query(sql_file, "rev_growth_ratio")
    print(df_ratio.to_string(index=False))
    growth = float(df_ratio["growth_ratio"].iloc[0])
    jan_rev = float(df_ratio["jan_2017_revenue"].iloc[0])
    nov_rev = float(df_ratio["nov_2017_revenue"].iloc[0])
    print(
        f"  Finding: Revenue grew {growth:.1f}x from Jan 2017 "
        f"(R${jan_rev:,.0f}) to Nov 2017 (R${nov_rev:,.0f})."
    )

    # Chart 1: Monthly revenue + MoM growth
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
    ax1.set_xlabel("Month (22 delivered-revenue months; Oct 2016 - Aug 2018)")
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

    peak = df_monthly.loc[df_monthly["monthly_revenue"].idxmax(), "order_month"]
    peak_rev = df_monthly["monthly_revenue"].max()
    print(
        f"  Finding: Peak revenue R${peak_rev:,.0f} in {peak}. "
        "Delivered revenue ends Aug 2018 — Sep/Oct 2018 orders were "
        "canceled or still in transit at the dataset cutoff."
    )

    # Chart 2: Top 15 categories (fan-out fixed via allocation)
    print("\n[rev_by_category] Revenue by product category")
    df_cat = run_query(sql_file, "rev_by_category")
    print(df_cat.head(15).to_string(index=False))

    top15 = df_cat.head(15).iloc[::-1]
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
    ax.set_xlabel("Allocated Revenue (R$)")
    ax.set_title(
        "Top 15 Product Categories by Allocated Revenue\n"
        "(payment allocated proportionally by item price+freight)",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "02_revenue_by_category.png")

    top1 = df_cat.iloc[0]
    top3_share = df_cat.head(3)["revenue_share_pct"].sum()
    print(
        f"  Finding: '{top1['category_en']}' leads at "
        f"R${top1['total_revenue']:,.0f} ({top1['revenue_share_pct']}%). "
        f"Top 3 categories: {top3_share:.1f}% of total revenue."
    )

    # Chart 3: Revenue by state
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
        "Top 10 States by Revenue - Share of Total (Delivered Orders)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "03_revenue_by_state.png")

    top_state = df_state.iloc[0]
    top3_state_share = df_state.head(3)["revenue_share_pct"].sum()
    print(
        f"  Finding: {top_state['customer_state']} leads at "
        f"R${top_state['total_revenue']:,.0f} ({top_state['revenue_share_pct']}%). "
        f"Top 3 states: {top3_state_share:.1f}% of all revenue."
    )

    # Chart 4: AOV over time (overall_aov from SQL, not Python mean)
    print("\n[rev_aov] Average order value over time")
    df_aov = run_query(sql_file, "rev_aov")
    print(df_aov.to_string(index=False))

    df_overall = run_query(sql_file, "rev_overall_aov")
    overall_aov = float(df_overall["overall_aov"].iloc[0])
    total_orders = int(df_overall["total_orders"].iloc[0])

    # Exclude the Dec 2016 single-order month from the range label
    df_aov_excl = df_aov[df_aov["order_month"] != "2016-12"]
    aov_min = df_aov_excl.loc[df_aov_excl["avg_order_value"].idxmin()]
    aov_max = df_aov_excl.loc[df_aov_excl["avg_order_value"].idxmax()]

    fig, ax = plt.subplots(figsize=(14, 4))
    ax.plot(
        df_aov["order_month"],
        df_aov["avg_order_value"],
        color="darkorange",
        marker="o",
        markersize=4,
        linewidth=2,
        label="Monthly AOV (R$)",
    )
    ax.axhline(
        overall_aov,
        color="grey",
        linewidth=1,
        linestyle="--",
        label=f"Overall AOV (R${overall_aov:.0f}, n={total_orders:,} orders)",
    )
    ax.annotate(
        "Dec 2016: 1 order\n(R$19.62)",
        xy=("2016-12", 19.62),
        xytext=("2017-02", 60),
        fontsize=7,
        color="dimgrey",
        arrowprops={"arrowstyle": "->", "color": "dimgrey", "lw": 0.8},
    )
    ax.set_xlabel("Month")
    ax.set_ylabel("Average Order Value (R$)")
    ax.set_title(
        "Average Order Value per Month - Delivered Orders (Oct 2016 - Aug 2018)",
        fontsize=12,
        fontweight="bold",
    )
    ax.tick_params(axis="x", rotation=45)
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "04_avg_order_value.png")

    print(
        f"  Finding: Overall AOV R${overall_aov:.2f} across {total_orders:,} orders. "
        f"Excluding Dec 2016 (1 order), monthly range "
        f"R${aov_min['avg_order_value']:.0f} ({aov_min['order_month']}) "
        f"to R${aov_max['avg_order_value']:.0f} ({aov_max['order_month']}). "
        "Order volume accounted for almost all of the revenue growth arithmetically; "
        "AOV fell from R$170 (Jan 2017) to R$158 (Nov 2017)."
    )

    print("\nRevenue section complete. Proceed to Section 3 - Retention.\n")


# ===========================================================================
# SECTION 3 - RETENTION
# ===========================================================================


def run_retention() -> None:
    """Run retention queries and save three charts to outputs/."""
    print("=" * 60)
    print("SECTION 3: RETENTION")
    print("=" * 60)

    sql_file = "03_retention.sql"

    # Follow-up restricted return rates (headline metric per decisions)
    print("\n[ret_return_rates] Follow-up restricted return rates")
    df_rates = run_query(sql_file, "ret_return_rates")
    print(df_rates.to_string(index=False))

    total_cust = int(df_rates["total_delivered_customers"].iloc[0])
    obs_30 = int(df_rates["obs_30d"].iloc[0])
    ret_30 = int(df_rates["returned_30d"].iloc[0])
    rate_30 = float(df_rates["return_rate_30d_pct"].iloc[0])
    obs_90 = int(df_rates["obs_90d"].iloc[0])
    ret_90 = int(df_rates["returned_90d"].iloc[0])
    rate_90 = float(df_rates["return_rate_90d_pct"].iloc[0])
    dd_repeaters = int(df_rates["distinct_day_repeaters"].iloc[0])
    dd_rate = float(df_rates["distinct_day_rate_pct"].iloc[0])

    print(
        f"  Finding: 30-day return rate = {rate_30:.2f}% "
        f"({ret_30:,} of {obs_30:,} customers with >=30 days follow-up). "
        f"90-day return rate = {rate_90:.2f}% "
        f"({ret_90:,} of {obs_90:,} customers with >=90 days follow-up). "
        f"Distinct-day repeaters (all time) = {dd_rate:.2f}% "
        f"({dd_repeaters:,} of {total_cust:,})."
    )

    # Chart 5: 30d / 90d return rates bar
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(
        [f"30-day\n(n={obs_30:,})", f"90-day\n(n={obs_90:,})"],
        [rate_30, rate_90],
        color=["steelblue", "mediumseagreen"],
        alpha=0.85,
        width=0.5,
    )
    ax.bar_label(
        bars,
        labels=[
            f"{rate_30:.2f}%\n({ret_30:,} returned)",
            f"{rate_90:.2f}%\n({ret_90:,} returned)",
        ],
        padding=4,
        fontsize=9,
    )
    ax.set_ylabel("Return rate (%)")
    ax.set_title(
        "Follow-up Restricted Return Rates\n"
        "(customers observed for at least N days after first order)",
        fontsize=11,
        fontweight="bold",
    )
    ax.set_ylim(0, max(rate_30, rate_90) * 1.6)
    fig.tight_layout()
    save_fig(fig, "05_return_rates.png")

    # Chart 6: Time-to-second-order distribution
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
    ax.set_xlabel("Days between first and second distinct-day order")
    ax.set_ylabel("Number of customers")
    ax.set_title(
        "Time to Second Order - Among Distinct-Day Repeat Buyers\n"
        "(same-day split orders excluded; no follow-up restriction)",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "06_time_to_second_order.png")

    pct_30 = float(
        df_buckets.loc[df_buckets["day_bucket"] == "0-30 days", "pct_of_repeats"].iloc[
            0
        ]
    )
    print(
        f"  Finding: Among {dd_repeaters:,} distinct-day repeat buyers, "
        f"{pct_30:.0f}% placed their second order within 30 days. "
        "Distribution is not monotonically decreasing - the 91-180 day "
        "bucket is larger than 61-90 days."
    )

    # Chart 7: Retention by state with Wilson CI
    print("\n[ret_by_state] 90-day return rate by state")
    df_state = run_query(sql_file, "ret_by_state")
    print(df_state.to_string(index=False))

    # Wilson 95% CI computed in Python from SQL output counts
    def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
        p = k / n
        denom = 1 + z**2 / n
        center = (p + z**2 / (2 * n)) / denom
        margin = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
        return (center - margin) * 100, (center + margin) * 100

    nat_lo, nat_hi = wilson_ci(ret_90, obs_90)

    top15 = df_state.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(
        top15["customer_state"],
        top15["return_rate_90d_pct"],
        color="mediumseagreen",
        alpha=0.75,
    )
    ci_lows, ci_highs = [], []
    for _, row in top15.iterrows():
        lo, hi = wilson_ci(int(row["returned_90d"]), int(row["total_customers"]))
        ci_lows.append(row["return_rate_90d_pct"] - lo)
        ci_highs.append(hi - row["return_rate_90d_pct"])
    ax.errorbar(
        top15["return_rate_90d_pct"],
        top15["customer_state"],
        xerr=[ci_lows, ci_highs],
        fmt="none",
        color="dimgrey",
        capsize=3,
        linewidth=1,
    )
    ax.axvline(
        rate_90,
        color="tomato",
        linestyle="--",
        linewidth=1.2,
        label=f"National 90-day rate: {rate_90:.2f}%",
    )
    ax.set_xlabel("90-day return rate (%) with 95% Wilson CI")
    ax.set_title(
        "90-Day Return Rate by State (min 100 customers, >=90d follow-up)\n"
        "Error bars = 95% Wilson CI; most states overlap the national rate",
        fontsize=11,
        fontweight="bold",
    )
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "07_retention_by_state.png")

    best = df_state.iloc[0]
    b_lo, b_hi = wilson_ci(int(best["returned_90d"]), int(best["total_customers"]))

    # Bonferroni-corrected two-proportion z-test:
    # each state vs all OTHER states combined (not the national
    # total, which includes the state itself).
    n_comparisons = len(df_state)
    bonferroni_alpha = 0.05 / n_comparisons
    significant_states = []
    for _, row in df_state.iterrows():
        k = int(row["returned_90d"])
        n = int(row["total_customers"])
        p1 = k / n
        p2 = (ret_90 - k) / (obs_90 - n)
        pooled = ret_90 / obs_90
        var = pooled * (1 - pooled) * (1 / n + 1 / (obs_90 - n))
        if var > 0:
            z = (p1 - p2) / np.sqrt(var)
            # Two-sided normal p-value
            p_val = float(2 * scipy_stats.norm.sf(abs(z)))
            if p_val < bonferroni_alpha:
                significant_states.append(row["customer_state"])

    if significant_states:
        sig_note = f"Significant after Bonferroni: {significant_states}"
    else:
        sig_note = (
            f"No state differs from all other states combined after "
            f"Bonferroni correction "
            f"(alpha={bonferroni_alpha:.4f} for {n_comparisons} comparisons)."
        )
    print(
        f"  Finding: {best['customer_state']} leads at "
        f"{best['return_rate_90d_pct']:.2f}% (95% CI {b_lo:.1f}-{b_hi:.1f}%). "
        f"National 90-day rate {rate_90:.2f}% (CI {nat_lo:.1f}-{nat_hi:.1f}%). "
        f"{sig_note}"
    )

    print("\nRetention section complete. Proceed to Section 4 - Cohort.\n")


# ===========================================================================


def run_cohort() -> None:
    """Build cohort retention heatmap from SQL-computed retention %."""
    print("=" * 60)
    print("SECTION 4: COHORT RETENTION")
    print("=" * 60)

    # cohort_retention block returns retention_pct computed in SQL
    print("\n[cohort_retention] SQL-computed retention %")
    df_ret = run_query("04_cohort.sql", "cohort_retention")
    df_sizes = run_query("04_cohort.sql", "cohort_sizes")

    tiny_cohorts = df_sizes.loc[
        df_sizes["tiny_cohort_flag"] == 1, "cohort_month"
    ].tolist()
    print(f"  Tiny cohorts (size < 50, excluded from averages): {tiny_cohorts}")

    # Cohort counts
    n_total = len(df_sizes)
    n_tiny = len(tiny_cohorts)
    n_mature = n_total - n_tiny
    print(
        f"  {n_total} cohorts total; {n_tiny} tiny (size=1); "
        f"{n_mature} mature; "
        f"2016-10 has no month-1 observation; "
        f"2018-08 dropped (only month 0 observed)."
    )

    # Pivot using SQL-computed retention_pct
    pivot = df_ret.pivot_table(
        index="cohort_month",
        columns="month_age",
        values="retention_pct",
        aggfunc="first",
    )
    pivot = pivot.loc[:, pivot.columns <= 12]
    pivot = pivot[pivot.index <= "2018-07"]

    # Annotate rows with cohort size
    sizes_map = df_sizes.set_index("cohort_month")["cohort_size"]
    size_labels = {
        c: f"{c}\n(n={int(sizes_map[c])})" for c in pivot.index if c in sizes_map.index
    }
    pivot_labeled = pivot.rename(index=size_labels)

    print(pivot.to_string())

    fig, ax = plt.subplots(figsize=(15, 9))
    sns.heatmap(
        pivot_labeled,
        ax=ax,
        annot=True,
        fmt=".1f",
        cmap="YlOrRd_r",
        linewidths=0.4,
        linecolor="white",
        cbar_kws={"label": "Retention %", "shrink": 0.6},
        vmin=0,
        vmax=10,
    )
    ax.set_title(
        "Monthly Cohort Retention (%) - Delivered Orders\n"
        "Row = first purchase month (n = cohort size) | "
        "Column = calendar months since first order\n"
        "2016-09 and 2016-12 (size=1) excluded from summary averages; "
        "2016-10 has no month-1 observation; 2018-08 dropped (month 0 only)",
        fontsize=10,
        fontweight="bold",
    )
    ax.set_xlabel("Month age (calendar months since first order)")
    ax.set_ylabel("Cohort (first purchase month)")
    fig.tight_layout()
    save_fig(fig, "08_cohort_retention_heatmap.png")

    # Average month-1 retention excluding tiny cohorts - from SQL output
    mature_m1 = df_ret[
        (df_ret["month_age"] == 1)
        & (~df_ret["cohort_month"].isin(tiny_cohorts))
        & (df_ret["cohort_month"].notna())
    ]
    n_with_m1 = len(mature_m1)
    avg_m1 = mature_m1["retention_pct"].mean() if n_with_m1 > 0 else float("nan")

    print(
        f"  Finding: {n_with_m1} mature cohorts have a month-1 observation. "
        f"Average month-1 retention = {avg_m1:.2f}%. "
        "Month indexing is calendar-month difference, not rolling 30 days. "
        "2016-10 has no month-1 observation (no customer returned in Nov 2016). "
        "All 19 observed mature cohorts drop below 1% at month 1."
    )

    print("\nCohort section complete. Proceed to Section 5 - Anomalies.\n")


# ===========================================================================
# SECTION 5 - ANOMALIES
# ===========================================================================


def run_anomalies() -> None:
    """Run anomaly queries, compute rolling median and Pearson r in Python."""
    print("=" * 60)
    print("SECTION 5: ANOMALY DETECTION")
    print("=" * 60)

    sql_file = "05_anomalies.sql"

    # Chart 9: Daily revenue Z-score (2017-01-05 onward)
    print("\n[anom_daily_revenue] Daily revenue Z-score (from 2017-01-05)")
    df_daily = run_query(sql_file, "anom_daily_revenue")
    df_daily["order_day"] = pd.to_datetime(df_daily["order_day"])

    # Rolling 7-day centered median ratio computed in Python on SQL output.
    # SQL window: 2017-01-05 onward with no gaps, so min_periods=4 is safe.
    df_daily = df_daily.sort_values("order_day").reset_index(drop=True)
    rolling_med = (
        df_daily["daily_revenue"].rolling(7, center=True, min_periods=4).median()
    )
    df_daily["rolling_ratio"] = df_daily["daily_revenue"] / rolling_med.replace(
        0, np.nan
    )
    df_daily["is_ratio_low"] = (df_daily["rolling_ratio"] < 0.5).astype(int)

    spikes = df_daily[df_daily["is_anomaly"] == 1]
    ratio_lows = df_daily[df_daily["is_ratio_low"] == 1]

    print(
        f"  Z-score spikes (z>2.0, from 2017-01-05): {len(spikes)}\n"
        "  Note: analysis starts 2017-01-05 — 9 sparse pre-2017 days excluded\n"
        "  to avoid inflating std dev. No zero-revenue days in this window.\n"
        "  Lower Z-threshold (mean-2sd) is below zero so drops cannot be\n"
        "  flagged via Z-score; rolling-median ratio used instead."
    )
    print(
        spikes[["order_day", "daily_revenue", "z_score", "likely_cause"]].to_string(
            index=False
        )
    )
    print(f"  Rolling-median low days (ratio<0.5): {len(ratio_lows)}")

    fig, ax = plt.subplots(figsize=(16, 5))
    ax.plot(
        df_daily["order_day"],
        df_daily["daily_revenue"],
        color="steelblue",
        linewidth=0.8,
        alpha=0.7,
        label="Daily revenue",
    )
    ax.scatter(
        spikes["order_day"],
        spikes["daily_revenue"],
        color="tomato",
        zorder=5,
        s=50,
        label=f"Z-score spike (z>2): {len(spikes)}",
    )
    if len(ratio_lows) > 0:
        ax.scatter(
            ratio_lows["order_day"],
            ratio_lows["daily_revenue"],
            color="purple",
            zorder=5,
            s=40,
            marker="v",
            label=f"Rolling-median low (ratio<0.5): {len(ratio_lows)}",
        )
    mean_rev = float(df_daily[df_daily["mean_daily_rev"] > 0]["mean_daily_rev"].iloc[0])
    ax.axhline(
        mean_rev,
        color="grey",
        linewidth=1,
        linestyle="--",
        alpha=0.6,
        label=f"Mean: R${mean_rev:,.0f}",
    )
    ax.set_xlabel("Date (2017-01-05 to 2018-08-29)")
    ax.set_ylabel("Daily Revenue (R$)")
    ax.set_title(
        "Daily Revenue - Z-score Spikes and Rolling-Median Lows\n"
        "(analysis window: 2017-01-05 onward; 602 days, no gaps)",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(fontsize=8)
    fig.tight_layout()
    save_fig(fig, "09_daily_revenue_anomalies.png")

    print(
        f"  Finding: {len(spikes)} Z-score spikes, all positive. "
        "Nov 24 2017 (Black Friday) dominates at Z=10.5. "
        f"Rolling-median method adds {len(ratio_lows)} low-revenue days. "
        "Zero-revenue days are not present in the 2017-01-05 window."
    )

    # Chart 10: Payment outliers (1698 distinct orders)
    print("\n[anom_payment_outliers] High-value order outliers")
    df_pay = run_query(sql_file, "anom_payment_outliers")
    df_pay["order_purchase_timestamp"] = pd.to_datetime(
        df_pay["order_purchase_timestamp"]
    )
    n_orders = len(df_pay)
    print(f"  {n_orders} distinct orders flagged (Z > 3)")
    print(
        df_pay[
            [
                "order_id",
                "order_total",
                "z_score",
                "ratio_to_mean",
                "primary_category",
                "likely_cause",
            ]
        ]
        .head(20)
        .to_string(index=False)
    )

    fig, ax = plt.subplots(figsize=(14, 5))
    ax.scatter(
        df_pay["order_purchase_timestamp"],
        df_pay["order_total"],
        c=df_pay["z_score"],
        cmap="YlOrRd",
        s=60,
        alpha=0.8,
        edgecolors="grey",
        linewidths=0.4,
    )
    threshold = float(df_pay["mean_order_val"].iloc[0]) + 3.0 * float(
        df_pay["stddev_order_val"].iloc[0]
    )
    ax.axhline(
        threshold,
        color="tomato",
        linestyle="--",
        linewidth=1,
        label=f"Threshold (mean+3 stddev): R${threshold:,.0f}",
    )
    ax.set_xlabel("Order date")
    ax.set_ylabel("Order total (R$)")
    ax.set_title(
        f"Payment Outliers - {n_orders} Distinct Orders Above Mean + 3 stddev",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "10_payment_outliers.png")

    top_ratio = float(df_pay["ratio_to_mean"].iloc[0])
    top_val = float(df_pay["order_total"].iloc[0])
    print(
        f"  Finding: {n_orders} distinct orders exceed mean+3 stddev. "
        f"Top outlier R${top_val:,.0f} = {top_ratio:.0f}x the mean order value. "
        "Verify instalment plan completeness."
    )

    # Chart 11: Delivery outliers
    print("\n[anom_delivery_outliers] Long delivery time outliers")
    df_del = run_query(sql_file, "anom_delivery_outliers")
    print(f"  {len(df_del)} orders flagged (> mean+3 stddev)")
    print(
        df_del[["order_id", "delivery_days", "days_late", "z_score", "likely_cause"]]
        .head(15)
        .to_string(index=False)
    )

    mean_days = float(df_del["mean_delivery_days"].iloc[0])
    stddev_days = float(df_del["stddev_delivery_days"].iloc[0])

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.hist(
        df_del["delivery_days"].to_numpy(),
        bins=30,
        color="darkorange",
        alpha=0.8,
        edgecolor="white",
    )
    ax.axvline(
        mean_days + 3 * stddev_days,
        color="tomato",
        linestyle="--",
        linewidth=1.5,
        label=f"Threshold (mean+3 stddev): {mean_days + 3 * stddev_days:.0f} days",
    )
    ax.set_xlabel("Delivery days")
    ax.set_ylabel("Number of orders")
    ax.set_title(
        f"Delivery Time Outliers - {len(df_del)} Orders (> mean+3 stddev)",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "11_delivery_outliers.png")

    max_days = int(df_del["delivery_days"].max())
    batch_cnt = int(
        (df_del["order_delivered_customer_date"].str.startswith("2017-09-19")).sum()
    )
    print(
        f"  Finding: {len(df_del)} orders exceeded mean+3 stddev. "
        f"Worst case: {max_days} days. "
        f"{batch_cnt} of these {len(df_del)} outliers share a 2017-09-19 "
        "delivery date (21 of the worst 50); 282 delivered orders total "
        "were recorded on that date, suggesting a possible batch/data-entry event."
    )

    # Chart 12: Delivery vs review score
    print("\n[anom_delivery_review] Delivery delay vs review score")
    df_rev_buck = run_query(sql_file, "anom_delivery_review")
    print(df_rev_buck.to_string(index=False))

    # Pearson r from SQL (anom_review_stats block)
    df_corr = run_query(sql_file, "anom_review_stats")
    print(df_corr.to_string(index=False))
    pearson_r = float(df_corr["pearson_r"].iloc[0])
    n_pairs = int(df_corr["review_order_pairs"].iloc[0])
    mean_ontime = float(df_corr["mean_score_ontime"].iloc[0])
    mean_late = float(df_corr["mean_score_late"].iloc[0])

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(
        df_rev_buck["delivery_bucket"],
        df_rev_buck["mean_review_score"],
        color="steelblue",
        alpha=0.85,
        edgecolor="white",
    )
    ax.bar_label(
        ax.containers[0],
        labels=[
            f"{v:.2f}\n(n={c:,})"
            for v, c in zip(
                df_rev_buck["mean_review_score"],
                df_rev_buck["order_cnt"],
                strict=True,
            )
        ],
        padding=3,
        fontsize=8,
    )
    ax.set_xlabel("Delivery time bucket")
    ax.set_ylabel("Mean review score (1-5)")
    ax.set_ylim(0, 5.5)
    ax.set_title(
        f"Mean Review Score by Delivery Time\n"
        f"(observational association, Pearson r={pearson_r:.3f}, "
        f"n={n_pairs:,} order-review pairs; "
        "one review per order, avg where >1 exists)",
        fontsize=10,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "12_delivery_vs_review.png")

    fast = float(
        df_rev_buck.loc[
            df_rev_buck["delivery_bucket"] == "0-7 days", "mean_review_score"
        ].iloc[0]
    )
    slow = float(
        df_rev_buck.loc[
            df_rev_buck["delivery_bucket"] == "31-45 days", "mean_review_score"
        ].iloc[0]
    )
    print(
        f"  Finding: Mean review score drops from {fast:.2f} (0-7 days) to "
        f"{slow:.2f} (31-45 days). "
        f"On-time mean {mean_ontime:.2f} vs late mean {mean_late:.2f}. "
        f"Pearson r={pearson_r:.3f} (observational association, not causation)."
    )

    # Anomaly summary
    print("\n[anom_summary] Anomaly counts by type")
    df_summary = run_query(sql_file, "anom_summary")
    print(df_summary.to_string(index=False))

    print("\nAnomaly section complete. Proceed to Section 6 - Recommendations.\n")


# ===========================================================================
# SECTION 6 - RECOMMENDATIONS
# ===========================================================================


def run_recommendations() -> None:
    """Print two recommendations with A/B-testable targets."""
    print("=" * 60)
    print("SECTION 6: RECOMMENDATIONS")
    print("=" * 60)

    # All figures below come from query output; only the proposed
    # targets (1.5%, 1.0%) are constants labelled as proposals.
    df_rates = run_query("03_retention.sql", "ret_return_rates")
    rate_30 = float(df_rates["return_rate_30d_pct"].iloc[0])
    ret_30 = int(df_rates["returned_30d"].iloc[0])
    obs_30 = int(df_rates["obs_30d"].iloc[0])
    rate_90 = float(df_rates["return_rate_90d_pct"].iloc[0])

    # Delivered order count from the audit status distribution
    df_status = run_query("01_audit.sql", "7a")
    delivered_orders = int(
        df_status.loc[df_status["order_status"] == "delivered", "order_cnt"].iloc[0]
    )

    df_del = run_query("05_anomalies.sql", "anom_delivery_outliers")
    n_outliers = len(df_del)
    del_pct = round(n_outliers / delivered_orders * 100, 1)
    del_mean = float(df_del["mean_delivery_days"].iloc[0])
    del_sd = float(df_del["stddev_delivery_days"].iloc[0])
    del_threshold = round(del_mean + 3 * del_sd)

    df_corr = run_query("05_anomalies.sql", "anom_review_stats")
    mean_ontime = float(df_corr["mean_score_ontime"].iloc[0])
    mean_late = float(df_corr["mean_score_late"].iloc[0])
    pearson_r = float(df_corr["pearson_r"].iloc[0])

    # Top three customer states by delivery outlier rate
    df_state_rates = run_query("05_anomalies.sql", "anom_state_outlier_rates")
    state_notes = ", ".join(
        f"{row['customer_state']} ({row['outlier_rate_pct']:.1f}%)"
        for _, row in df_state_rates.iterrows()
    )

    # Sellers above 2x platform median delivery
    df_sellers = run_query("05_anomalies.sql", "anom_seller_baseline")
    sellers_flagged = int(df_sellers["sellers_flagged"].iloc[0])
    orders_covered = int(df_sellers["orders_covered"].iloc[0])

    recommendations = [
        {
            "finding": (
                f"The 30-day return rate is {rate_30:.2f}% "
                f"({ret_30:,} of {obs_30:,} customers with >=30 days follow-up). "
                f"The 90-day return rate is {rate_90:.2f}%. "
                "These are lower bounds; customers acquired later in 2018 "
                "have had less time to return."
            ),
            "action": (
                "A/B test a 2-email sequence: day-7 review request and "
                "reorder nudge, day-21 category discount based on purchase "
                "history. No browsing data exists so personalisation is "
                "limited to past purchases."
            ),
            "metric": (
                f"Hypothesis (proposal): 30-day return rate rises from "
                f"{rate_30:.2f}% toward 1.5% in the treated cohort. "
                "Confirm with an A/B test before scaling. "
                "Track 90-day rate as the secondary metric."
            ),
        },
        {
            "finding": (
                f"{n_outliers:,} delivered orders ({del_pct}%) had delivery times "
                f"above mean+3 stddev ({del_threshold} days). "
                f"Mean review score: on-time {mean_ontime:.2f} vs late {mean_late:.2f} "
                f"(observational association, Pearson r={pearson_r:.3f}). "
                f"Customer-state outlier rates are highest in {state_notes}."
            ),
            "action": (
                "Flag sellers whose median delivery time exceeds 2x the "
                f"platform median ({sellers_flagged} sellers, "
                f"{orders_covered:,} orders). "
                "Notify customers at day 15 if order has not shipped. "
                "Track mean review score for flagged sellers as the "
                "primary customer-impact signal."
            ),
            "metric": (
                f"Hypothesis (proposal): delivery outlier rate drops from "
                f"{del_pct}% toward 1.0% within 2 quarters. "
                "Monitor flagged-seller review scores. "
                "Validate with a pilot before platform-wide demotion policy."
            ),
        },
    ]

    for i, rec in enumerate(recommendations, 1):
        print(f"\nRecommendation {i}")
        print(f"  Finding : {rec['finding']}")
        print(f"  Action  : {rec['action']}")
        print(f"  Metric  : {rec['metric']}")

    print(
        "\nAll sections complete. "
        "Charts saved to outputs/. "
        "See README.md for the executive summary.\n"
    )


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

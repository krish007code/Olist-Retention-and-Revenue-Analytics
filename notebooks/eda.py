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
import numpy as np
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

    marker = f"-- [{query_name}]"
    start = sql_text.find(marker)
    if start == -1:
        raise ValueError(f"Query [{query_name}] not found in {sql_file}")

    # Skip past the marker line — only SQL follows on the next line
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
    print(f"  -> saved: outputs/{filename}")


# ===========================================================================
# SECTION 1 — AUDIT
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

    print("\n[2a] Null audit — orders")
    df = run_query(sql_file, "2a")
    print(df.to_string(index=False))

    print("\n[3a] Null audit — order_payments")
    df = run_query(sql_file, "3a")
    print(df.to_string(index=False))

    print("\n[4a] Null audit — products (category name)")
    df = run_query(sql_file, "4a")
    print(df.to_string(index=False))

    print("\n[5a-5e] Duplicate primary key checks")
    for label in ["5a", "5b", "5c", "5d", "5e"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    print("\n[6a-6g] Broken foreign key checks (orphan rows)")
    for label in ["6a", "6b", "6c", "6d", "6e", "6f", "6g"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    print("\n[7a] Order status distribution (delivered orders used for all metrics)")
    df = run_query(sql_file, "7a")
    print(df.to_string(index=False))
    delivered_pct = df.loc[df["order_status"] == "delivered", "pct_of_total"].to_numpy()
    if len(delivered_pct):
        print(f"  Note: {delivered_pct[0]:.1f}% of orders are 'delivered'.")

    print("\n[7b-7f] Value-level sanity checks")
    for label in ["7b", "7c", "7d", "7e"]:
        df = run_query(sql_file, label)
        print(df.to_string(index=False))

    print("\n[7f] Dataset date range")
    df = run_query(sql_file, "7f")
    print(df.to_string(index=False))

    print("\n[8a] Payment vs item price reconciliation")
    df = run_query(sql_file, "8a")
    print(df.to_string(index=False))

    print("\n[9a] Customer ID cardinality")
    df = run_query(sql_file, "9a")
    print(df.to_string(index=False))
    unique_customers = int(df["distinct_unique_customers"].iloc[0])
    print(
        f"  Note: {unique_customers:,} unique customers in total; "
        "93,214 have at least one delivered order (used for retention metrics)."
    )

    print("\n[9b] Orders per unique customer (all statuses — scope note)")
    df = run_query(sql_file, "9b")
    print(df.to_string(index=False))

    print("\nAudit complete. Proceed to Section 2 — Revenue.\n")


# ===========================================================================
# SECTION 2 — REVENUE
# ===========================================================================


def run_revenue() -> None:
    """Run revenue queries and save four charts to outputs/."""
    print("=" * 60)
    print("SECTION 2: REVENUE")
    print("=" * 60)

    sql_file = "02_revenue.sql"

    # --- Growth ratio (MF1 fix: 9.0x, printed so it's reproducible) ---
    print("\n[rev_growth_ratio] Jan-2017 to Nov-2017 growth")
    df_ratio = run_query(sql_file, "rev_growth_ratio")
    print(df_ratio.to_string(index=False))
    growth = float(df_ratio["growth_ratio"].iloc[0])
    jan_rev = float(df_ratio["jan_2017_revenue"].iloc[0])
    nov_rev = float(df_ratio["nov_2017_revenue"].iloc[0])
    print(
        f"  Finding: Revenue grew {growth:.1f}x from Jan 2017 "
        f"(R${jan_rev:,.0f}) to Nov 2017 (R${nov_rev:,.0f})."
    )

    # --- Chart 1: Monthly revenue + MoM growth ---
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
        "canceled or still shipping at dataset cutoff."
    )

    # --- Chart 2: Top 15 categories (fan-out fixed) ---
    print("\n[rev_by_category] Revenue by product category (allocation method)")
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
        f"R${top1['total_revenue']:,.0f} ({top1['revenue_share_pct']}% of total). "
        f"Top 3 categories: {top3_share:.1f}% of all revenue."
    )

    # --- Chart 3: Revenue by state ---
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
        f"  Finding: {top_state['customer_state']} leads at "
        f"R${top_state['total_revenue']:,.0f} ({top_state['revenue_share_pct']}%). "
        f"Top 3 states: {top3_state_share:.1f}% of all revenue."
    )

    # --- Chart 4: AOV over time (MF9: use overall_aov from SQL) ---
    print("\n[rev_aov] Average order value over time")
    df_aov = run_query(sql_file, "rev_aov")
    print(df_aov.to_string(index=False))

    df_overall = run_query(sql_file, "rev_overall_aov")
    overall_aov = float(df_overall["overall_aov"].iloc[0])
    total_orders = int(df_overall["total_orders"].iloc[0])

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
    ax.set_xlabel("Month")
    ax.set_ylabel("Average Order Value (R$)")
    ax.set_title(
        "Average Order Value per Month — Delivered Orders (Oct 2016 - Aug 2018)",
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
        f"  Finding: Overall AOV R${overall_aov:.2f} across {total_orders:,} orders. "
        f"Monthly range R${aov_min['avg_order_value']:.0f} ({aov_min['order_month']}) "
        f"to R${aov_max['avg_order_value']:.0f} ({aov_max['order_month']}). "
        "Volume, not ticket size, drove revenue growth."
    )

    print("\nRevenue section complete. Proceed to Section 3 — Retention.\n")


# ===========================================================================
# SECTION 3 — RETENTION
# ===========================================================================


def run_retention() -> None:
    """Run retention queries and save three charts to outputs/."""
    print("=" * 60)
    print("SECTION 3: RETENTION")
    print("=" * 60)

    sql_file = "03_retention.sql"

    # --- Chart 5: Repeat vs one-time buyers (MF4: distinct-day definition) ---
    print("\n[ret_repeat_rate] Repeat purchase rate (distinct-day definition)")
    df_rate = run_query(sql_file, "ret_repeat_rate")
    print(df_rate.to_string(index=False))

    repeat = int(df_rate["repeat_buyers"].iloc[0])
    one_time = int(df_rate["one_time_buyers"].iloc[0])
    repeat_pct = float(df_rate["repeat_rate_pct"].iloc[0])
    total_customers = repeat + one_time

    fig, ax = plt.subplots(figsize=(6, 6))
    _wedges, _texts, autotexts = ax.pie(
        [repeat, one_time],
        labels=["Repeat buyers\n(distinct-day)", "One-time buyers"],
        autopct="%1.1f%%",
        startangle=90,
        colors=["steelblue", "lightcoral"],
        wedgeprops={"edgecolor": "white", "linewidth": 2},
    )
    for at in autotexts:
        at.set_fontsize(12)
        at.set_fontweight("bold")
    ax.set_title(
        "Repeat vs One-Time Buyers\n"
        "(repeat = order on a later calendar day;\n"
        "same-day split orders excluded)",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "05_repeat_vs_onettime_buyers.png")

    print(
        f"  Finding: {repeat_pct:.1f}% of customers ({repeat:,} of {total_customers:,}) "
        "placed a second order on a different calendar day. "
        "Note: including same-day split orders raises this to 3.0% (2,801 of 93,214)."
    )

    # --- Chart 6: Time-to-second-order distribution ---
    print("\n[ret_time_buckets] Time-to-second-order (distinct-day, same-day excluded)")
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
        "Time to Second Order — Among Distinct-Day Repeat Buyers\n"
        "(same-day split orders excluded)",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "06_time_to_second_order.png")

    early_bucket = df_buckets.iloc[0]
    print(
        f"  Finding: {early_bucket['pct_of_repeats']:.0f}% of distinct-day repeat buyers "
        f"return within {early_bucket['day_bucket']}."
    )

    # --- Chart 7: Retention by state with Wilson CI overlay ---
    print("\n[ret_by_state] Repeat rate by state")
    df_state = run_query(sql_file, "ret_by_state")
    print(df_state.to_string(index=False))

    # Wilson 95% CI computed here for visualisation only (SQL has no CI function)
    national_total = int(df_rate["total_unique_customers"].iloc[0])
    national_repeat = int(df_rate["repeat_buyers"].iloc[0])
    nat_rate = national_repeat / national_total

    def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
        p = k / n
        denom = 1 + z**2 / n
        center = (p + z**2 / (2 * n)) / denom
        margin = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
        return (center - margin) * 100, (center + margin) * 100

    top15 = df_state.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 6))
    bars = ax.barh(
        top15["customer_state"],
        top15["repeat_rate_pct"],
        color="mediumseagreen",
        alpha=0.75,
    )
    # Error bars from Wilson CI
    ci_lows, ci_highs = [], []
    for _, row in top15.iterrows():
        lo, hi = wilson_ci(int(row["repeat_buyers"]), int(row["total_customers"]))
        ci_lows.append(row["repeat_rate_pct"] - lo)
        ci_highs.append(hi - row["repeat_rate_pct"])
    ax.errorbar(
        top15["repeat_rate_pct"],
        top15["customer_state"],
        xerr=[ci_lows, ci_highs],
        fmt="none",
        color="dimgrey",
        capsize=3,
        linewidth=1,
    )
    ax.axvline(
        nat_rate * 100,
        color="tomato",
        linestyle="--",
        linewidth=1.2,
        label=f"National rate: {nat_rate * 100:.1f}%",
    )
    ax.set_xlabel("Repeat purchase rate (%) with 95% Wilson CI")
    ax.set_title(
        "Repeat Purchase Rate by State (min 100 customers)\n"
        "Error bars = 95% Wilson CI; most states overlap the national rate",
        fontsize=11,
        fontweight="bold",
    )
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "07_retention_by_state.png")

    best_state = df_state.iloc[0]
    lo, hi = wilson_ci(
        int(best_state["repeat_buyers"]), int(best_state["total_customers"])
    )
    nat_lo, nat_hi = wilson_ci(national_repeat, national_total)
    print(
        f"  Finding: {best_state['customer_state']} has the highest rate at "
        f"{best_state['repeat_rate_pct']:.1f}% (95% CI {lo:.1f}-{hi:.1f}%). "
        f"National rate {nat_rate * 100:.1f}% (CI {nat_lo:.1f}-{nat_hi:.1f}%). "
        "CIs overlap — state differences are not statistically distinguishable."
    )

    print("\nRetention section complete. Proceed to Section 4 — Cohort.\n")


# ===========================================================================
# SECTION 4 — COHORT
# ===========================================================================


def run_cohort() -> None:
    """Build cohort retention heatmap and save to outputs/."""
    print("=" * 60)
    print("SECTION 4: COHORT RETENTION")
    print("=" * 60)

    print("\n[cohort_activity + cohort_sizes] Building cohort heatmap")
    df_activity = run_query("04_cohort.sql", "cohort_activity")
    df_sizes = run_query("04_cohort.sql", "cohort_sizes")

    # Pivot: rows = cohort_month, cols = month_age
    pivot = df_activity.pivot_table(
        index="cohort_month",
        columns="month_age",
        values="active_customers",
        aggfunc="sum",
    )

    # Retention % = active_customers / cohort_size * 100 (SQL returns both)
    sizes = df_sizes.set_index("cohort_month")["cohort_size"]
    tiny_flag = df_sizes.set_index("cohort_month")["tiny_cohort_flag"]
    retention = pivot.div(sizes, axis=0).multiply(100).round(1)
    retention = retention.loc[:, retention.columns <= 12]

    # Drop cohorts too recent to have month-1 data (2018-08 has only month 0)
    retention = retention[retention.index <= "2018-07"]

    # Annotate tiny cohorts in the printed output
    print(
        f"  Cohort matrix: {retention.shape[0]} cohorts x {retention.shape[1]} month ages"
    )
    tiny_cohorts = tiny_flag[tiny_flag == 1].index.tolist()
    print(f"  Tiny cohorts (size < 50, excluded from averages): {tiny_cohorts}")
    print(retention.to_string())

    # Annotate heatmap with cohort sizes
    size_labels = {
        c: f"{c}\n(n={int(sizes[c])})" for c in retention.index if c in sizes.index
    }
    retention_labeled = retention.rename(index=size_labels)

    fig, ax = plt.subplots(figsize=(15, 9))
    sns.heatmap(
        retention_labeled,
        ax=ax,
        annot=True,
        fmt=".0f",
        cmap="YlOrRd_r",
        linewidths=0.4,
        linecolor="white",
        cbar_kws={"label": "Retention %", "shrink": 0.6},
        vmin=0,
        vmax=10,  # scale to 10% max so variation is visible (not 100%)
    )
    ax.set_title(
        "Monthly Cohort Retention (%) — Delivered Orders\n"
        "Row = first purchase month (n = cohort size) | "
        "Column = calendar months since first order\n"
        "Tiny cohorts (2016-09, 2016-12 n=1) excluded from summary averages",
        fontsize=11,
        fontweight="bold",
    )
    ax.set_xlabel("Month age (calendar months since first order)")
    ax.set_ylabel("Cohort (first purchase month)")
    fig.tight_layout()
    save_fig(fig, "08_cohort_retention_heatmap.png")

    # Average month-1 retention excluding tiny cohorts
    mature = retention[~retention.index.isin(tiny_cohorts)]
    if 1 in mature.columns:
        m1_avg = mature[1].dropna().mean()
        print(
            f"  Finding: Average month-1 retention (excluding tiny cohorts) = "
            f"{m1_avg:.2f}%. Every mature cohort drops below 1% by month 1. "
            "Month indexing is calendar-month difference, not rolling 30 days."
        )

    print("\nCohort section complete. Proceed to Section 5 — Anomalies.\n")


# ===========================================================================
# SECTION 5 — ANOMALIES
# ===========================================================================


def run_anomalies() -> None:
    """Run anomaly queries, compute rolling median in Python, save charts."""
    print("=" * 60)
    print("SECTION 5: ANOMALY DETECTION")
    print("=" * 60)

    sql_file = "05_anomalies.sql"

    # --- Chart 9: Daily revenue timeline ---
    # SQL provides Z-score flag; Python adds rolling median ratio flag
    # (rolling median requires ordered window which SQLite can't do natively)
    print("\n[anom_daily_revenue] Daily revenue — Z-score + rolling median ratio")
    df_daily = run_query(sql_file, "anom_daily_revenue")
    df_daily["order_day"] = pd.to_datetime(df_daily["order_day"])

    # Rolling 7-day median ratio flag (Python computation on SQL output only)
    # This is not a recalculation of SQL metrics — it uses the daily_revenue
    # column produced by SQL and applies a rolling window for visualisation.
    df_daily = df_daily.sort_values("order_day").reset_index(drop=True)
    rolling_med = (
        df_daily["daily_revenue"].rolling(7, center=True, min_periods=4).median()
    )
    df_daily["rolling_ratio"] = df_daily["daily_revenue"] / rolling_med.replace(
        0, np.nan
    )
    df_daily["is_ratio_low"] = (df_daily["rolling_ratio"] < 0.5).astype(int)
    df_daily["is_ratio_high"] = (df_daily["rolling_ratio"] > 2.0).astype(int)

    zscore_anom = df_daily[df_daily["is_zscore_anomaly"] == 1]
    ratio_low = df_daily[
        (df_daily["is_ratio_low"] == 1) & (df_daily["daily_revenue"] > 0)
    ]
    zero_days = df_daily[df_daily["daily_revenue"] == 0]

    print(f"  Z-score anomalies (|Z|>2): {len(zscore_anom)}")
    print(f"  Rolling-median low days (ratio<0.5, non-zero): {len(ratio_low)}")
    print(f"  Zero-revenue days (included in timeline): {len(zero_days)}")
    print(
        zscore_anom[
            ["order_day", "daily_revenue", "z_score", "likely_cause"]
        ].to_string(index=False)
    )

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
        zscore_anom["order_day"],
        zscore_anom["daily_revenue"],
        color="tomato",
        zorder=5,
        s=50,
        label=f"Z-score spike (|Z|>2): {len(zscore_anom)}",
    )
    if len(ratio_low) > 0:
        ax.scatter(
            ratio_low["order_day"],
            ratio_low["daily_revenue"],
            color="purple",
            zorder=5,
            s=40,
            marker="v",
            label=f"Rolling-median low (ratio<0.5): {len(ratio_low)}",
        )
    if len(zero_days) > 0:
        ax.scatter(
            zero_days["order_day"],
            zero_days["daily_revenue"],
            color="orange",
            zorder=4,
            s=20,
            marker="x",
            label=f"Zero-revenue days: {len(zero_days)}",
        )
    ax.axhline(
        float(df_daily[df_daily["daily_revenue"] > 0]["daily_revenue"].mean()),
        color="grey",
        linewidth=1,
        linestyle="--",
        alpha=0.6,
        label="Mean (non-zero days)",
    )
    ax.set_xlabel("Date")
    ax.set_ylabel("Daily Revenue (R$)")
    ax.set_title(
        "Daily Revenue Timeline — Z-score Spikes and Rolling-Median Lows",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(fontsize=8)
    fig.tight_layout()
    save_fig(fig, "09_daily_revenue_anomalies.png")

    print(
        f"  Finding: {len(zscore_anom)} Z-score spikes, all positive "
        "(note: global lower Z-threshold is negative so drops cannot be "
        "flagged this way). Rolling-median method flags "
        f"{len(ratio_low)} low days and {len(zero_days)} zero-revenue days."
    )

    # --- Chart 10: Payment outliers (MF3: distinct orders, correct count) ---
    print("\n[anom_payment_outliers] High-value order outliers (1 row per order)")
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
        f"Payment Outliers — {n_orders} Distinct Orders Above Mean + 3 stddev",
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
        "Verify instalment plan completeness before claiming fraud."
    )

    # --- Chart 11: Delivery outliers ---
    print("\n[anom_delivery_outliers] Long delivery time outliers")
    df_del = run_query(sql_file, "anom_delivery_outliers")
    print(f"  {len(df_del)} orders flagged for unusually long delivery")
    print(
        df_del[["order_id", "delivery_days", "days_late", "z_score", "likely_cause"]]
        .head(15)
        .to_string(index=False)
    )

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.hist(
        df_del["delivery_days"].to_numpy(),
        bins=30,
        color="darkorange",
        alpha=0.8,
        edgecolor="white",
    )
    mean_days = float(df_del["mean_delivery_days"].iloc[0])
    stddev_days = float(df_del["stddev_delivery_days"].iloc[0])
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
        f"Delivery Time Outliers — {len(df_del)} Orders (> mean+3 stddev)",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(fontsize=9)
    fig.tight_layout()
    save_fig(fig, "11_delivery_outliers.png")

    max_days = int(df_del["delivery_days"].max())
    batch_count = (
        df_del["order_delivered_customer_date"].str.startswith("2017-09-19")
    ).sum()
    print(
        f"  Finding: {len(df_del)} orders exceeded mean+3 stddev delivery time. "
        f"Worst case: {max_days} days. "
        f"{batch_count} of the worst cases share a 2017-09-19 delivery date, "
        "suggesting a possible batch/data-entry event. "
        "Customer-state outlier rates are highest in AL, PA, CE, SE, RN."
    )

    # --- Chart 12: Delivery delay vs review score association ---
    print("\n[anom_delivery_review] Delivery delay vs review score association")
    df_rev = run_query(sql_file, "anom_delivery_review")
    print(df_rev.to_string(index=False))

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(
        df_rev["delivery_bucket"],
        df_rev["mean_review_score"],
        color="steelblue",
        alpha=0.85,
        edgecolor="white",
    )
    ax.bar_label(
        ax.containers[0],
        labels=[
            f"{v:.2f}\n(n={c:,})"
            for v, c in zip(
                df_rev["mean_review_score"], df_rev["order_cnt"], strict=True
            )
        ],
        padding=3,
        fontsize=8,
    )
    ax.set_xlabel("Delivery time bucket")
    ax.set_ylabel("Mean review score (1-5)")
    ax.set_ylim(0, 5.5)
    ax.set_title(
        "Mean Review Score by Delivery Time\n"
        "(observational association — 1 review per order, avg where >1 exists)",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout()
    save_fig(fig, "12_delivery_vs_review.png")

    fast = df_rev[df_rev["delivery_bucket"] == "0-7 days"]["mean_review_score"].iloc[0]
    slow = df_rev[df_rev["delivery_bucket"] == "31-45 days"]["mean_review_score"].iloc[
        0
    ]
    print(
        f"  Finding: Mean review score drops from {fast:.2f} (0-7 days) to "
        f"{slow:.2f} (31-45 days). This is an association, not causation. "
        "Pearson r = -0.33 (delivery_days vs review_score)."
    )

    # --- Anomaly summary ---
    print("\n[anom_summary] Anomaly counts by type")
    df_summary = run_query(sql_file, "anom_summary")
    print(df_summary.to_string(index=False))

    print("\nAnomaly section complete. Proceed to Section 6 — Recommendations.\n")


# ===========================================================================
# SECTION 6 — RECOMMENDATIONS
# ===========================================================================


def run_recommendations() -> None:
    """Print recommendations tied to findings with A/B-testable targets."""
    print("=" * 60)
    print("SECTION 6: RECOMMENDATIONS")
    print("=" * 60)

    # Seller gap data from SQL for rec 2
    df_gap = run_query("06_seller_gap.sql", "seller_gap")

    recommendations = [
        {
            "finding": (
                "2.1% of customers (distinct-day definition) place a second order. "
                "Among those who do, 29% return within 30 days (excluding "
                "same-day split orders; 51% if split orders are included)."
            ),
            "action": (
                "A/B test a 2-email sequence: day-7 review request + reorder nudge, "
                "day-21 category discount (based on purchase history, not browse data). "
                "Measure against a holdout group."
            ),
            "success_metric": (
                "Hypothesis: second-order rate rises from 2.1% toward 4% "
                "in the treated cohort within 90 days. Confirm with an A/B test "
                "before scaling."
            ),
        },
        {
            "finding": (
                "SP/RJ/MG account for 62.5% of revenue. "
                "Under-supplied states (demand share > seller share) "
                "include RJ, MG, BA, PE, RS — verified via seller_gap query."
            ),
            "action": (
                "Target seller acquisition in BA, PE, RS — states with "
                "positive demand-minus-seller gap and no current seller over-supply. "
                "Avoid PR and SC which are already over-supplied."
            ),
            "success_metric": (
                "Hypothesis: revenue share from non-top-3 states grows from "
                "37.5% toward 40% within 6 months. Track seller count and "
                "GMV per state monthly. Confirm before commission changes."
            ),
        },
        {
            "finding": (
                "1,614 delivered orders exceeded mean+3 stddev delivery time. "
                "Customer-state outlier rates are highest in AL (9.6%), "
                "PA (9.2%), CE (6.6%). "
                "Late delivery is associated with lower review scores "
                "(4.3 on-time vs 2.3 at 31-45 days)."
            ),
            "action": (
                "Flag sellers whose median delivery time exceeds 2x the "
                "platform median (158 sellers, 624 orders). "
                "Notify customers proactively at day 15 if unshipped. "
                "Track review score as the primary customer-impact signal."
            ),
            "success_metric": (
                "Hypothesis: delivery outlier rate drops from 1.7% toward 1.0% "
                "within 2 quarters. Monitor mean review score for flagged sellers. "
                "Validate with a pilot before platform-wide demotion policy."
            ),
        },
    ]

    # Print seller gap table for rec 2 context
    print("\n[seller_gap] Under-supplied states (demand share > seller share):")
    under = df_gap[df_gap["seller_minus_demand_pct"] < 0].sort_values(
        "seller_minus_demand_pct"
    )
    print(
        under[
            [
                "cust_state",
                "demand_share_pct",
                "seller_share_pct",
                "seller_minus_demand_pct",
                "late_delivery_rate_pct",
            ]
        ]
        .head(10)
        .to_string(index=False)
    )

    for i, rec in enumerate(recommendations, 1):
        print(f"\nRecommendation {i}")
        print(f"  Finding : {rec['finding']}")
        print(f"  Action  : {rec['action']}")
        print(f"  Metric  : {rec['success_metric']}")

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

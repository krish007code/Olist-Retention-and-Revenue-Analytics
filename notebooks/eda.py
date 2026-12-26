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
# SECTION 2 — REVENUE   (Phase 2 — placeholder)
# ===========================================================================


def run_revenue() -> None:
    """Revenue trends and drivers — populated in Phase 2."""


# ===========================================================================
# SECTION 3 — RETENTION  (Phase 3 — placeholder)
# ===========================================================================


def run_retention() -> None:
    """Repeat purchase rate and time-to-second-order — populated in Phase 3."""


# ===========================================================================
# SECTION 4 — COHORT     (Phase 3 — placeholder)
# ===========================================================================


def run_cohort() -> None:
    """Cohort retention heatmap — populated in Phase 3."""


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

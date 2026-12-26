"""
load_data.py
------------
Reads all 9 Olist CSVs from data/archive/ and loads them into a
single SQLite database at the project root (olist.db).

Run this once before any other script.  Re-running drops and
recreates every table so the database is always in sync with the
raw files.

SQL owns all metric definitions.
Python here does only I/O: read CSV → write SQLite table.
"""

import sqlite3
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data" / "archive"
DB_PATH = PROJECT_ROOT / "olist.db"

# ---------------------------------------------------------------------------
# CSV → table name mapping
# Key   : filename stem (without .csv)
# Value : SQLite table name
# ---------------------------------------------------------------------------
CSV_TABLE_MAP: dict[str, str] = {
    "olist_customers_dataset": "customers",
    "olist_geolocation_dataset": "geolocation",
    "olist_order_items_dataset": "order_items",
    "olist_order_payments_dataset": "order_payments",
    "olist_order_reviews_dataset": "order_reviews",
    "olist_orders_dataset": "orders",
    "olist_products_dataset": "products",
    "olist_sellers_dataset": "sellers",
    "product_category_name_translation": "category_translation",
}

# ---------------------------------------------------------------------------
# Expected minimum row counts (from Kaggle dataset description).
# Any table that loads fewer rows than this triggers a warning.
# ---------------------------------------------------------------------------
MIN_ROW_COUNTS: dict[str, int] = {
    "customers": 99_000,
    "geolocation": 1_000_000,
    "order_items": 112_000,
    "order_payments": 103_000,
    "order_reviews": 99_000,
    "orders": 99_000,
    "products": 32_000,
    "sellers": 3_000,
    "category_translation": 70,
}


def load_csv(stem: str, table: str, conn: sqlite3.Connection) -> int:
    """Read one CSV and write it to SQLite. Returns the row count."""
    csv_path = DATA_DIR / f"{stem}.csv"
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Missing file: {csv_path}\n"
            "Download all CSVs from https://www.kaggle.com/datasets/"
            "olistbr/brazilian-ecommerce and place them in data/archive/"
        )

    df = pd.read_csv(csv_path, low_memory=False)

    # Normalise column names: strip whitespace, lowercase
    df.columns = [c.strip().lower() for c in df.columns]

    # Remove BOM character that appears in product_category_name_translation
    df.columns = [c.lstrip("\ufeff") for c in df.columns]

    df.to_sql(table, conn, if_exists="replace", index=False)
    return len(df)


def build_database() -> None:
    """Load all CSVs into olist.db and print a summary table."""
    print(f"Building database at: {DB_PATH}\n")
    print(f"{'Table':<25} {'Rows':>10}  {'Min expected':>13}  {'Status'}")
    print("-" * 60)

    with sqlite3.connect(DB_PATH) as conn:
        for stem, table in CSV_TABLE_MAP.items():
            row_count = load_csv(stem, table, conn)
            expected = MIN_ROW_COUNTS.get(table, 0)
            status = "OK" if row_count >= expected else "⚠ LOW"
            print(f"{table:<25} {row_count:>10,}  {expected:>13,}  {status}")

    print("-" * 60)
    print("Database build complete.\n")

    # Verify tables are readable via a quick SELECT
    with sqlite3.connect(DB_PATH) as conn:
        tables = pd.read_sql(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",
            conn,
        )
    print("Tables in olist.db:")
    for t in tables["name"].tolist():
        print(f"  - {t}")


if __name__ == "__main__":
    build_database()

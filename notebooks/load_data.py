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
# Exact row counts from the Kaggle dataset (version 7, Oct 2018 snapshot).
# load_data.py raises an error if any table does not match exactly.
# This catches truncated downloads, wrong dataset versions, or extra rows.
# ---------------------------------------------------------------------------
EXACT_ROW_COUNTS: dict[str, int] = {
    "customers": 99_441,
    "geolocation": 1_000_163,
    "order_items": 112_650,
    "order_payments": 103_886,
    "order_reviews": 99_224,
    "orders": 99_441,
    "products": 32_951,
    "sellers": 3_095,
    "category_translation": 71,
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
    print(f"{'Table':<25} {'Rows':>10}  {'Expected':>10}  {'Status'}")
    print("-" * 60)

    errors: list[str] = []

    with sqlite3.connect(DB_PATH) as conn:
        for stem, table in CSV_TABLE_MAP.items():
            row_count = load_csv(stem, table, conn)
            expected = EXACT_ROW_COUNTS.get(table, 0)
            if row_count == expected:
                status = "OK"
            else:
                status = f"ERROR (got {row_count:,}, expected {expected:,})"
                errors.append(f"  {table}: {status}")
            print(f"{table:<25} {row_count:>10,}  {expected:>10,}  {status}")

    print("-" * 60)

    if errors:
        print("\nRow count mismatches detected:")
        for e in errors:
            print(e)
        print(
            "\nCheck that you have the correct Kaggle dataset version "
            "(olistbr/brazilian-ecommerce). "
            "Download again if counts differ."
        )
        raise SystemExit(1)

    print("Database build complete.\n")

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

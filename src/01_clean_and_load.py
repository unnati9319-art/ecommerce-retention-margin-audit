"""
Step 1: Data Cleaning, QA Validation, and SQLite Loading
Project: ecommerce-retention-margin-audit (Northstar Goods)

Reads 3 messy raw CSVs as strings (preventing silent type guessing),
applies explicit cleaning rules, prints a Data QA audit report,
saves clean CSVs to data/clean/, and loads a Star-Schema-ready
SQLite database at data/clean/store.db with PK/FK constraints.
"""

from pathlib import Path
import sqlite3
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
CLEAN_DIR = BASE_DIR / "data" / "clean"
DB_PATH = CLEAN_DIR / "store.db"

CLEAN_DIR.mkdir(parents=True, exist_ok=True)


# ---------- Helper Functions ----------

def parse_mixed_date(series: pd.Series) -> pd.Series:
    """
    Parse dates explicitly across YYYY-MM-DD and DD/MM/YYYY formats
    so day/month never get accidentally swapped.
    Invalid strings (e.g., '', 'TBD') become NaT.
    """
    s = series.str.strip()
    iso_dates = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    dmy_dates = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso_dates.fillna(dmy_dates)


def parse_money(series: pd.Series) -> pd.Series:
    """Strip '$', ',', and whitespace, then convert to numeric float."""
    cleaned = (
        series.str.strip()
        .str.replace("$", "", regex=False)
        .str.replace(",", "", regex=False)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def parse_discount_pct(series: pd.Series) -> pd.Series:
    """Strip '%' and whitespace, then convert to numeric float (0-100 scale)."""
    cleaned = series.str.strip().str.replace("%", "", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


# ---------- Table Cleaners ----------

def clean_customers(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw_count = len(df)

    df["customer_id"] = df["customer_id"].str.strip()
    dupes = df["customer_id"].duplicated().sum()
    df = df.drop_duplicates(subset=["customer_id"], keep="first").copy()

    df["signup_date"] = parse_mixed_date(df["signup_date"])
    missing_signup = int(df["signup_date"].isna().sum())

    city_map = {
        "new york": "New York",
        "nyc": "New York",
        "ny": "New York",
        "san francisco": "San Francisco",
        "sf": "San Francisco",
        "los angeles": "Los Angeles",
        "la": "Los Angeles",
        "chicago": "Chicago",
        "chi": "Chicago",
        "austin": "Austin",
        "seattle": "Seattle",
        "boston": "Boston",
    }
    df["city"] = (
        df["city"].str.strip().str.lower().map(city_map).fillna("Unknown")
    )

    channel_map = {
        "organic search": "Organic Search",
        "organic": "Organic Search",
        "email / referral": "Email / Referral",
        "email/referral": "Email / Referral",
        "referral": "Email / Referral",
        "google shopping": "Google Shopping",
        "google": "Google Shopping",
        "google ads": "Google Shopping",
        "instagram ads": "Instagram Ads",
        "insta": "Instagram Ads",
        "ig ads": "Instagram Ads",
    }
    df["acquisition_channel"] = (
        df["acquisition_channel"]
        .str.strip()
        .str.lower()
        .map(channel_map)
        .fillna("Unknown")
    )

    # Store ISO date strings cleanly for SQLite (None for missing signup_date)
    df["signup_date"] = df["signup_date"].dt.strftime("%Y-%m-%d")
    df.loc[df["signup_date"].isna(), "signup_date"] = None

    print("[customers.csv]")
    print(f"  Raw rows: {raw_count} | Dropped duplicate IDs: {dupes} | Clean rows: {len(df)}")
    print(f"  Missing signup_date kept as NULL: {missing_signup}")
    return df


def clean_orders(path: Path, valid_customer_ids: set[str]) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw_count = len(df)

    df["order_id"] = df["order_id"].str.strip()
    df["customer_id"] = df["customer_id"].str.strip()

    dupes = df["order_id"].duplicated().sum()
    df = df.drop_duplicates(subset=["order_id"], keep="first").copy()

    # Drop orphan orders with unknown customer_id (none expected, good QA habit)
    orphans = (~df["customer_id"].isin(valid_customer_ids)).sum()
    df = df[df["customer_id"].isin(valid_customer_ids)].copy()

    df["order_date"] = parse_mixed_date(df["order_date"])
    bad_dates = int(df["order_date"].isna().sum())
    df = df.dropna(subset=["order_date"]).copy()

    df["order_status"] = df["order_status"].str.strip().str.lower()
    valid_statuses = {"completed", "cancelled", "returned"}
    invalid_status = int((~df["order_status"].isin(valid_statuses)).sum())
    df.loc[~df["order_status"].isin(valid_statuses), "order_status"] = "unknown"

    df["shipping_fee"] = parse_money(df["shipping_fee"])
    missing_shipping = int(df["shipping_fee"].isna().sum())
    # Treat missing shipping_fee as NULL (never guess 0 without knowing policy)
    # In our SQL we will keep shipping separate from item-level revenue anyway.

    df["order_date"] = df["order_date"].dt.strftime("%Y-%m-%d")

    print("[orders.csv]")
    print(
        f"  Raw rows: {raw_count} | Dropped dupes: {dupes} | Dropped orphans: {orphans} "
        f"| Dropped blank/invalid order_date: {bad_dates} | Clean rows: {len(df)}"
    )
    print(
        f"  Missing shipping_fee kept as NULL: {missing_shipping} | "
        f"Unknown status rows: {invalid_status}"
    )
    return df


def clean_order_items(path: Path, valid_order_ids: set[str]) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw_count = len(df)

    df["item_id"] = df["item_id"].str.strip()
    df["order_id"] = df["order_id"].str.strip()
    df["product_name"] = df["product_name"].str.strip()

    dupes = df["item_id"].duplicated().sum()
    df = df.drop_duplicates(subset=["item_id"], keep="first").copy()

    # Remove items belonging to orders dropped earlier (e.g., invalid order_date)
    orphans = (~df["order_id"].isin(valid_order_ids)).sum()
    df = df[df["order_id"].isin(valid_order_ids)].copy()

    # Standardize category & backfill blank/'N/A' from product_name lookup
    cat_clean = df["category"].str.strip().str.lower()
    cat_map = {
        "electronics": "Electronics",
        "home": "Home",
        "kitchen": "Kitchen",
        "fitness": "Fitness",
    }
    df["category"] = cat_clean.map(cat_map)
    missing_cat_before = int(df["category"].isna().sum())

    # Build reliable lookup map from valid (product_name -> category) rows
    product_to_cat = (
        df.dropna(subset=["category"])
        .groupby("product_name")["category"]
        .first()
        .to_dict()
    )
    df["category"] = df["category"].fillna(df["product_name"].map(product_to_cat))
    df["category"] = df["category"].fillna("Unknown")
    imputed_cat = missing_cat_before - int((df["category"] == "Unknown").sum())

    # Parse numeric columns
    df["quantity"] = pd.to_numeric(df["quantity"].str.strip(), errors="coerce")
    df["unit_price"] = parse_money(df["unit_price"])
    df["unit_cost"] = parse_money(df["unit_cost"])
    df["discount_pct"] = parse_discount_pct(df["discount_pct"])

    # Drop impossible quantities (<= 0 or null) and impossible prices/costs
    bad_qty = int((df["quantity"].isna() | (df["quantity"] <= 0)).sum())
    df = df[df["quantity"].notna() & (df["quantity"] > 0)].copy()
    df["quantity"] = df["quantity"].astype(int)

    bad_price = int((df["unit_price"].isna() | (df["unit_price"] <= 0)).sum())
    bad_cost = int((df["unit_cost"].isna() | (df["unit_cost"] <= 0)).sum())
    df = df[(df["unit_price"] > 0) & (df["unit_cost"] > 0)].copy()

    # Handle discount_pct: drop out-of-range (<0 or >100); fill missing blank with 0.0 (no promo)
    missing_disc = int(df["discount_pct"].isna().sum())
    bad_disc = int(
        (df["discount_pct"].notna() & ~df["discount_pct"].between(0, 100)).sum()
    )
    df = df[df["discount_pct"].isna() | df["discount_pct"].between(0, 100)].copy()
    df["discount_pct"] = df["discount_pct"].fillna(0.0)

    print("[order_items.csv]")
    print(
        f"  Raw rows: {raw_count} | Dropped dupes: {dupes} | Dropped orphans: {orphans} | "
        f"Dropped qty<=0: {bad_qty} | Dropped invalid discount: {bad_disc} | Clean rows: {len(df)}"
    )
    print(
        f"  Categories backfilled via product_name lookup: {imputed_cat}/{missing_cat_before} | "
        f"Blank discount_pct set to 0%: {missing_disc} | Bad price/cost: {bad_price}/{bad_cost}"
    )
    return df


# ---------- QA Assertions & SQLite Loader ----------

def run_qa_assertions(customers: pd.DataFrame, orders: pd.DataFrame, items: pd.DataFrame) -> None:
    assert customers["customer_id"].is_unique, "Duplicate customer_id found!"
    assert orders["order_id"].is_unique, "Duplicate order_id found!"
    assert items["item_id"].is_unique, "Duplicate item_id found!"

    assert orders["customer_id"].isin(customers["customer_id"]).all(), "Orphan customer_id in orders!"
    assert items["order_id"].isin(orders["order_id"]).all(), "Orphan order_id in order_items!"

    assert (items["quantity"] > 0).all(), "Non-positive quantity remains!"
    assert (items["unit_price"] > 0).all(), "Non-positive unit_price remains!"
    assert (items["unit_cost"] > 0).all(), "Non-positive unit_cost remains!"
    assert items["discount_pct"].between(0, 100).all(), "Discount outside 0-100% remains!"
    print("\n[QA ASSERTIONS] All uniqueness, FK integrity, and domain checks PASSED.")


def load_to_sqlite(customers: pd.DataFrame, orders: pd.DataFrame, items: pd.DataFrame) -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(
            """
            CREATE TABLE customers (
                customer_id TEXT PRIMARY KEY,
                signup_date TEXT,
                city TEXT NOT NULL,
                acquisition_channel TEXT NOT NULL
            );

            CREATE TABLE orders (
                order_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                order_date TEXT NOT NULL,
                order_status TEXT NOT NULL,
                shipping_fee REAL,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            );

            CREATE TABLE order_items (
                item_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_price REAL NOT NULL CHECK (unit_price > 0),
                unit_cost REAL NOT NULL CHECK (unit_cost > 0),
                discount_pct REAL NOT NULL CHECK (discount_pct BETWEEN 0 AND 100),
                FOREIGN KEY (order_id) REFERENCES orders(order_id)
            );
            """
        )

        customers.to_sql("customers", conn, if_exists="append", index=False)
        orders.to_sql("orders", conn, if_exists="append", index=False)
        items.to_sql("order_items", conn, if_exists="append", index=False)

        # Verify SQLite row counts match DataFrames
        for table, expected in [
            ("customers", len(customers)),
            ("orders", len(orders)),
            ("order_items", len(items)),
        ]:
            actual = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert actual == expected, f"Mismatch in {table}: {actual} != {expected}"

    print(f"[SQLITE] Loaded clean tables with PK/FK constraints into: {DB_PATH}")


def main():
    print("=== Northstar Goods: Data Cleaning & QA Report ===\n")
    customers = clean_customers(RAW_DIR / "customers.csv")
    print()
    orders = clean_orders(RAW_DIR / "orders.csv", set(customers["customer_id"]))
    print()
    items = clean_order_items(RAW_DIR / "order_items.csv", set(orders["order_id"]))

    run_qa_assertions(customers, orders, items)

    customers.to_csv(CLEAN_DIR / "customers_clean.csv", index=False)
    orders.to_csv(CLEAN_DIR / "orders_clean.csv", index=False)
    items.to_csv(CLEAN_DIR / "order_items_clean.csv", index=False)
    print(f"[CSV] Saved cleaned CSVs to: {CLEAN_DIR}")

    load_to_sqlite(customers, orders, items)

    # Quick headline reconciliation for sanity check
    completed_ids = set(orders.loc[orders["order_status"] == "completed", "order_id"])
    comp_items = items[items["order_id"].isin(completed_ids)].copy()
    net_rev = (
        comp_items["quantity"]
        * comp_items["unit_price"]
        * (1 - comp_items["discount_pct"] / 100.0)
    ).sum()
    gross_profit = net_rev - (comp_items["quantity"] * comp_items["unit_cost"]).sum()
    print(
        f"\n[SANITY CHECK] Completed Orders: {len(completed_ids)} | "
        f"Net Revenue: ${net_rev:,.2f} | Gross Profit: ${gross_profit:,.2f} "
        f"({gross_profit / net_rev * 100:.1f}% margin)"
    )


if __name__ == "__main__":
    main()

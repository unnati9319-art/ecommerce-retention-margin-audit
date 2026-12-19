"""
Step 0: Generate realistic, messy synthetic e-commerce raw data
for the Northstar Goods starter portfolio project.

Creates 3 linked tables with intentional real-world data bugs:
  - data/raw/customers.csv    (Grain: 1 row = 1 customer)
  - data/raw/orders.csv       (Grain: 1 row = 1 order)
  - data/raw/order_items.csv  (Grain: 1 row = 1 line item inside an order)
"""

from pathlib import Path
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
CLEAN_DIR = BASE_DIR / "data" / "clean"
SQL_DIR = BASE_DIR / "sql"
OUTPUTS_DIR = BASE_DIR / "outputs"

for d in (RAW_DIR, CLEAN_DIR, SQL_DIR, OUTPUTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

START_DATE = datetime(2025, 1, 1)
END_DATE = datetime(2025, 12, 31)

# Product catalog: (product_name, category, unit_price, unit_cost)
CATALOG = [
    ("4K Ultrawide Monitor", "Electronics", 1049.00, 650.00),
    ("Noise-Canceling Headphones", "Electronics", 229.00, 138.00),
    ("USB-C Docking Station", "Electronics", 139.00, 82.00),
    ("Mechanical Keyboard", "Electronics", 119.00, 68.00),
    ("Portable SSD 2TB", "Electronics", 159.00, 96.00),
    ("Smart Desk Lamp", "Home", 68.00, 31.00),
    ("Memory Foam Pillow", "Home", 54.00, 23.00),
    ("Weighted Blanket", "Home", 112.00, 52.00),
    ("Ceramic Planter Set", "Home", 42.00, 19.00),
    ("Cast Iron Skillet", "Kitchen", 64.00, 28.00),
    ("Chef Knife 8-Inch", "Kitchen", 89.00, 39.00),
    ("Insulated Coffee Tumbler", "Kitchen", 32.00, 13.00),
    ("Pour-Over Kettle", "Kitchen", 74.00, 33.00),
    ("Resistance Bands Set", "Fitness", 36.00, 14.00),
    ("Cork Yoga Mat", "Fitness", 69.00, 28.00),
    ("Adjustable Kettlebell", "Fitness", 115.00, 50.00),
    ("Foam Roller Pro", "Fitness", 44.00, 18.00),
]

CITY_VARIANTS = {
    "New York": ["New York", "nyc", "NY", "New York "],
    "San Francisco": ["San Francisco", "SF", "san francisco"],
    "Los Angeles": ["Los Angeles", "LA", "los angeles "],
    "Chicago": ["Chicago", "chicago", "CHI"],
    "Austin": ["Austin", "austin", "Austin "],
    "Seattle": ["Seattle", "seattle"],
    "Boston": ["Boston", "boston "],
}

CHANNEL_VARIANTS = {
    "Organic Search": ["Organic Search", "organic", "Organic "],
    "Email / Referral": ["Email / Referral", "referral", "Email/Referral"],
    "Google Shopping": ["Google Shopping", "google", "Google Ads"],
    "Instagram Ads": ["Instagram Ads", "insta", "IG Ads"],
}


def random_date(start: datetime, end: datetime) -> datetime:
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


def messy_date_str(dt: datetime, prob_alt: float = 0.16) -> str:
    if random.random() < prob_alt:
        return dt.strftime("%d/%m/%Y")
    return dt.strftime("%Y-%m-%d")


def messy_money_str(val: float, prob_dirty: float = 0.18) -> str:
    if random.random() < prob_dirty:
        if val >= 1000:
            return f"${val:,.2f}"
        return random.choice([f"${val:.2f}", f" {val:.2f} "])
    return f"{val:.2f}"


def generate_customers(n_customers: int = 460):
    rows = []
    meta = {}  # clean info used to simulate coherent orders

    for i in range(1, n_customers + 1):
        cid = f"CUST-{i:04d}"
        # More Instagram signups in H2 2025 to create a realistic cohort retention dip
        month = np.random.choice(
            range(1, 13),
            p=[0.06, 0.06, 0.07, 0.07, 0.07, 0.08, 0.10, 0.10, 0.10, 0.10, 0.10, 0.09],
        )
        day = random.randint(1, 28)
        signup_dt = datetime(2025, int(month), day)

        if month <= 6:
            channel = np.random.choice(
                ["Organic Search", "Email / Referral", "Google Shopping", "Instagram Ads"],
                p=[0.34, 0.20, 0.26, 0.20],
            )
        else:
            channel = np.random.choice(
                ["Organic Search", "Email / Referral", "Google Shopping", "Instagram Ads"],
                p=[0.20, 0.11, 0.24, 0.45],
            )

        city = random.choice(list(CITY_VARIANTS.keys()))

        meta[cid] = {
            "signup_dt": signup_dt,
            "channel": channel,
            "city": city,
        }

        dirty_city = random.choice(CITY_VARIANTS[city]) if random.random() < 0.25 else city
        dirty_channel = (
            random.choice(CHANNEL_VARIANTS[channel]) if random.random() < 0.25 else channel
        )
        signup_str = messy_date_str(signup_dt)
        if random.random() < 0.02:
            signup_str = ""  # missing signup date

        rows.append(
            {
                "customer_id": cid,
                "signup_date": signup_str,
                "city": dirty_city,
                "acquisition_channel": dirty_channel,
            }
        )

    # Inject duplicate customer rows
    dupes = random.sample(rows, 10)
    rows.extend([dict(r) for r in dupes])
    random.shuffle(rows)
    return rows, meta


def generate_orders_and_items(cust_meta: dict):
    orders = []
    items = []
    order_seq = 1
    item_seq = 1

    # Retention probability per channel (probability of placing subsequent monthly orders)
    repeat_prob_map = {
        "Email / Referral": 0.62,
        "Organic Search": 0.50,
        "Google Shopping": 0.34,
        "Instagram Ads": 0.16,
    }
    first_order_prob_map = {
        "Email / Referral": 0.94,
        "Organic Search": 0.90,
        "Google Shopping": 0.88,
        "Instagram Ads": 0.84,
    }

    for cid, info in cust_meta.items():
        signup_dt = info["signup_dt"]
        channel = info["channel"]

        # ~10-15% sign up and never place an order (great for LEFT JOIN analysis!)
        if random.random() > first_order_prob_map[channel]:
            continue

        # Generate Month-0 order
        order_dates = [signup_dt + timedelta(days=random.randint(0, 12))]

        # Simulate repeat orders across later months in 2025
        current_dt = order_dates[0]
        p_repeat = repeat_prob_map[channel]
        for step in range(1, 7):
            # Decay probability naturally over time
            step_prob = p_repeat * (0.80 ** (step - 1))
            if random.random() < step_prob:
                gap = random.randint(25, 42)
                next_dt = current_dt + timedelta(days=gap)
                if next_dt <= END_DATE:
                    order_dates.append(next_dt)
                    current_dt = next_dt
                else:
                    break
            else:
                break

        for odt in order_dates:
            if odt > END_DATE:
                odt = END_DATE

            oid = f"ORD-{order_seq:05d}"
            order_seq += 1

            status = np.random.choice(
                ["completed", "cancelled", "returned"], p=[0.88, 0.07, 0.05]
            )
            if random.random() < 0.12:
                status = random.choice([status.upper(), f" {status} ", status.title()])

            shipping_raw = np.random.choice([0.00, 7.99, 9.99, 14.99], p=[0.30, 0.25, 0.30, 0.15])
            if random.random() < 0.025:
                shipping_str = ""
            elif random.random() < 0.15:
                shipping_str = f"${shipping_raw:.2f}"
            else:
                shipping_str = f"{shipping_raw:.2f}"

            odt_str = messy_date_str(odt)
            if random.random() < 0.015:
                odt_str = random.choice(["", "TBD"])

            orders.append(
                {
                    "order_id": oid,
                    "customer_id": cid,
                    "order_date": odt_str,
                    "order_status": status,
                    "shipping_fee": shipping_str,
                }
            )

            # Number of distinct line items in this order (1 to 4)
            n_items = int(np.random.choice([1, 2, 3, 4], p=[0.42, 0.34, 0.17, 0.07]))
            chosen_products = random.sample(CATALOG, k=n_items)

            for prod_name, cat, price, cost in chosen_products:
                iid = f"ITM-{item_seq:06d}"
                item_seq += 1

                # Slight bulk quantities for right-skewed AOV
                qty = int(np.random.choice([1, 2, 3, 5], p=[0.66, 0.22, 0.09, 0.03]))

                # Realistic discounting story:
                # Electronics gets heavy flash promos in H2 (18-35%), crushing gross margin.
                # Instagram Ads also attracts steeper coupon usage.
                base_disc = 0
                if cat == "Electronics" and odt.month >= 7:
                    base_disc = int(np.random.choice([10, 20, 25, 30, 35], p=[0.10, 0.20, 0.30, 0.25, 0.15]))
                elif cat == "Electronics":
                    base_disc = int(np.random.choice([0, 5, 10, 15], p=[0.35, 0.25, 0.25, 0.15]))
                elif channel == "Instagram Ads":
                    base_disc = int(np.random.choice([0, 10, 15, 20], p=[0.25, 0.25, 0.30, 0.20]))
                else:
                    base_disc = int(np.random.choice([0, 5, 10], p=[0.55, 0.30, 0.15]))

                # Dirty formatting on discount_pct
                if random.random() < 0.12:
                    disc_str = f"{base_disc}%"
                elif random.random() < 0.02:
                    disc_str = ""
                else:
                    disc_str = str(base_disc)

                cat_str = cat
                if random.random() < 0.12:
                    cat_str = random.choice([cat.lower(), f"{cat} ", cat.upper()])
                elif random.random() < 0.015:
                    cat_str = random.choice(["", "N/A"])

                items.append(
                    {
                        "item_id": iid,
                        "order_id": oid,
                        "product_name": prod_name,
                        "category": cat_str,
                        "quantity": qty,
                        "unit_price": messy_money_str(price),
                        "unit_cost": messy_money_str(cost),
                        "discount_pct": disc_str,
                    }
                )

    # Inject a handful of invalid edge-case rows into order_items
    for idx in random.sample(range(len(items)), 14):
        items[idx]["quantity"] = random.choice([-1, -2, 0])
    for idx in random.sample(range(len(items)), 10):
        items[idx]["discount_pct"] = random.choice(["120", "-10", "150%"])

    # Inject duplicate orders and duplicate items
    orders.extend([dict(r) for r in random.sample(orders, 28)])
    items.extend([dict(r) for r in random.sample(items, 42)])

    random.shuffle(orders)
    random.shuffle(items)
    return orders, items


def main():
    cust_rows, cust_meta = generate_customers(n_customers=1200)
    order_rows, item_rows = generate_orders_and_items(cust_meta)

    pd.DataFrame(cust_rows).to_csv(RAW_DIR / "customers.csv", index=False)
    pd.DataFrame(order_rows).to_csv(RAW_DIR / "orders.csv", index=False)
    pd.DataFrame(item_rows).to_csv(RAW_DIR / "order_items.csv", index=False)

    print(f"Generated raw data in: {RAW_DIR}")
    print(f"  customers.csv   : {len(cust_rows)} rows (unique customer_id: {len({r['customer_id'] for r in cust_rows})})")
    print(f"  orders.csv      : {len(order_rows)} rows (unique order_id   : {len({r['order_id'] for r in order_rows})})")
    print(f"  order_items.csv : {len(item_rows)} rows (unique item_id    : {len({r['item_id'] for r in item_rows})})")


if __name__ == "__main__":
    main()

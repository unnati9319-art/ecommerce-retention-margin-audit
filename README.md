# Northstar Goods: E-Commerce Retention & Margin Audit

An end-to-end **SQL + Python** data analysis case study investigating why a D2C e-commerce store's **profits stalled and customer retention declined** despite rising H2 2025 revenue.

**Tech Stack:** Python (`pandas`, `numpy`, `matplotlib`), SQLite (`sqlite3` with PK/FK constraints), SQL (CTEs, `LEFT JOIN`, `CASE WHEN`, Window Functions `LAG` / `ROW_NUMBER` / `MIN() OVER`).

---

## Executive Summary

Across **1,357 completed orders** in 2025 (**$495,226.85** net revenue, **$179,018.85** gross profit, **36.1%** overall margin):

1. **H2 revenue grew, but profit stalled:** Monthly gross margin fell from a **42.2% H1 average** to **29.5%–35.8% in H2**, driven by steep Electronics discounts (**6.1% → 24.3% avg discount**).
2. **Deep discounts erased margin:** Electronics H2 revenue climbed +39% ($134.1K → $186.5K), yet **gross profit fell by $9.8K** ($46.9K → $37.1K). Line items discounted **26%+** yielded just **11.4% margin** ($6.2K profit on $54.8K revenue).
3. **Paid social drove volume, not loyalty:** **Instagram Ads** acquired the most buyers (`n = 325`), yet delivered an **11.1% repeat rate** and **$133.90 profit/buyer**—compared to **51.9%** and **$242.04** for **Email / Referral**.
4. **Cohort retention halved in H2:** Month-1 repeat retention dropped from **35.8% (May cohort)** to **17.4% (November cohort)** as acquisition shifted heavily toward discount-driven Instagram buyers.

---

## Data Model & Table Grain

The raw export contains **3 linked relational tables** modeled cleanly into SQLite (`data/clean/store.db`) with `PRIMARY KEY`, `FOREIGN KEY`, and `CHECK` constraints:

| Table | Grain *(1 Row = ...)* | Keys | Role |
| :--- | :--- | :--- | :--- |
| `customers` | 1 signed-up customer | `customer_id` (PK) | Acquisition channel, signup date, city |
| `orders` | 1 order | `order_id` (PK), `customer_id` (FK) | Order date, status, order-level shipping fee |
| `order_items` | 1 product line item inside an order | `item_id` (PK), `order_id` (FK) | Product, category, qty, unit price/cost, discount % |

> **Modeling safeguard:** `shipping_fee` lives at **order grain** and is intentionally excluded from line-item revenue/margin joins to prevent fan-out double counting. Only `order_status = 'completed'` orders count toward financial metrics.

---

## Data Cleaning & QA Audit

Raw exports (`data/raw/`) contain realistic quality issues cleaned systematically in [`src/01_clean_and_load.py`](./src/01_clean_and_load.py):

| Table | Raw Rows | Cleaned Rows | Key Fixes Logged |
| :--- | :---: | :---: | :--- |
| `customers.csv` | 1,210 | **1,200** | Dropped 10 duplicate IDs; standardized city/channel labels; parsed mixed `YYYY-MM-DD` & `DD/MM/YYYY` dates; kept 23 blank `signup_date` as `NULL` |
| `orders.csv` | 1,609 | **1,558** | Dropped 28 duplicates & 23 blank/`TBD` `order_date`; standardized order status; kept 28 blank `shipping_fee` as `NULL` |
| `order_items.csv` | 3,034 | **2,932** | Dropped 42 duplicates, 36 orphan items (from dropped orders), 14 rows with `quantity <= 0`, and 10 invalid discounts (`-10`, `120`, `150%`); stripped `$`/`,`/`%`; backfilled **45/45** blank/`N/A` categories via `product_name` lookup; filled 56 blank `discount_pct` with `0%` |

All PK uniqueness, foreign-key integrity, and numeric range checks pass via Python `assert` statements and SQLite schema constraints.

### Headline KPIs (`Q1`)
| Total Signed-Up | Buying Customers | Zero-Order Customers (`LEFT JOIN`) | Completed Orders *(with valid items)* | Mean AOV | Median AOV |
| :---: | :---: | :---: | :---: | :---: | :---: |
| 1,200 | 973 | **227** (18.9%) | 1,357 | $364.94 | **$202.30** |

*Note: Mean AOV ($364.94) sits well above Median AOV ($202.30) due to right-skew from bulk orders and the $1,049 4K Ultrawide Monitor.*

---

## Key Findings

### 1. H2 Revenue Growth Masked a Sharp Margin Squeeze
![Monthly Revenue, Gross Profit & Margin](./outputs/01_monthly_revenue_margin.png)

### 2. Heavy Electronics Discounts (>15%) Eroded Profitability
![Category H1 vs H2 Margin & Discount Tier Cliff](./outputs/02_category_discount_margin.png)

- `Home`, `Kitchen`, and `Fitness` stayed steady at **52%–57% margins** all year.
- `Electronics` accounted for **395 of 484** line items discounted above 15%.
- Moving from `1–15%` off (**40.4% margin**) to `26%+` off (**11.4% margin**) collapses profit per dollar sold by more than 70%.

### 3. Instagram Ads Delivered Volume, Not Repeat Buyers
![Channel Repeat Rate & Profit per Buyer](./outputs/03_channel_retention_profit.png)

- **Email / Referral:** **51.9%** repeat rate | **1.71** avg orders | **$242.04** profit/buyer
- **Organic Search:** **42.3%** repeat rate | **1.62** avg orders | **$234.49** profit/buyer
- **Google Shopping:** **25.5%** repeat rate | **1.33** avg orders | **$159.35** profit/buyer
- **Instagram Ads:** **11.1%** repeat rate | **1.11** avg orders | **$133.90** profit/buyer

### 4. Monthly Cohort Retention Halved From May to November
![Monthly Cohort Retention Heatmap](./outputs/04_cohort_retention_heatmap.png)

*Future months beyond December 2025 are cleanly masked as `—` (right-censored) rather than shown as `0%`.*

---

## Recommendations ("So What?")

1. **Cap Electronics promos at 15% (replace blanket 25%–35% flash sales with bundles).**
   - *Sensitivity estimate (H2 Electronics items currently discounted >15%):*
     - Flat unit volume → **+$23.6K** gross profit
     - Conservative −10% volume loss → **+$18.5K** gross profit
     - Stress-test −20% volume loss → **+$13.4K** gross profit
2. **Reallocate part of Instagram Ads budget toward Email / Referral & high-margin categories.**
   - Email/Referral buyers repeat at **4.7×** the rate of Instagram buyers and deliver **+81% higher gross profit/buyer**. Promote `Fitness`, `Kitchen`, and `Home` (52%–57% margins) as entry products rather than discounted Electronics.
3. **Target the 227 zero-order signups (18.9% of customers).**
   - Trigger a simple 10%-off first-purchase nudge (capped below the 15% cliff) or product-guide email sequence 48 hours after signup—no extra ad spend required.

---

## Repository Structure

```text
ecommerce-retention-margin-audit/
├── data/
│   ├── raw/                        # 3 messy source CSV exports
│   └── clean/                      # Cleaned CSVs + SQLite store.db
├── sql/
│   └── analysis.sql                # 7 commented SQL queries (Q1–Q7)
├── src/
│   ├── 00_generate_raw_data.py     # Reproducible synthetic data generator
│   ├── 01_clean_and_load.py        # Cleaning, QA assertions & SQLite loader
│   └── 02_analyze_and_plot.py      # Runs SQL & exports 4 PNG charts
├── outputs/                        # Presentation-ready PNG charts
├── .gitignore
└── README.md
```

## How to Reproduce

```bash
# 1. Generate raw messy CSVs (optional — already included)
python src/00_generate_raw_data.py

# 2. Clean data, run QA checks, and build data/clean/store.db
python src/01_clean_and_load.py

# 3. Execute SQL analysis and regenerate all 4 charts in outputs/
python src/02_analyze_and_plot.py
```

*Requires Python 3.10+ with `pandas`, `numpy`, and `matplotlib` (uses Python's built-in `sqlite3`).*

---

### Data Note
This portfolio case study uses a **reproducible synthetic dataset** generated with a fixed seed (`SEED = 42` in `src/00_generate_raw_data.py`) to simulate realistic e-commerce schema design, messy export anomalies, margin compression, and cohort retention dynamics.

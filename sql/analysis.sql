-- =====================================================================
-- Northstar Goods: E-Commerce Retention & Margin Audit
-- SQL Analysis Queries (SQLite)
-- Database: data/clean/store.db
--
-- Key Business Rule: Only orders with order_status = 'completed'
-- count toward net revenue, gross profit, and retention metrics.
-- Shipping fees live at ORDER grain and are excluded from line-item
-- product margin calculations to avoid fan-out double counting.
-- =====================================================================


-- ---------------------------------------------------------------------
-- Q1: Executive KPIs & Signed-Up Customer Conversion (LEFT JOIN + Grain)
-- Concepts: LEFT JOIN (catches 0-order users), DISTINCT, order grain
-- ---------------------------------------------------------------------
WITH order_totals AS (
    SELECT
        o.order_id,
        o.customer_id,
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)) AS order_rev,
        SUM(oi.quantity * oi.unit_cost) AS order_cogs
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'completed'
    GROUP BY o.order_id, o.customer_id
),
ranked_orders AS (
    SELECT
        order_rev,
        ROW_NUMBER() OVER (ORDER BY order_rev) AS rn,
        COUNT(*) OVER () AS total_orders
    FROM order_totals
)
SELECT
    (SELECT COUNT(*) FROM customers) AS total_signed_up_customers,
    (SELECT COUNT(DISTINCT customer_id) FROM order_totals) AS buying_customers,
    (SELECT COUNT(*) FROM customers c
     LEFT JOIN order_totals ot ON c.customer_id = ot.customer_id
     WHERE ot.order_id IS NULL) AS zero_completed_order_customers,
    (SELECT COUNT(*) FROM order_totals) AS completed_orders,
    ROUND((SELECT SUM(order_rev) FROM order_totals), 2) AS total_net_revenue,
    ROUND((SELECT SUM(order_rev - order_cogs) FROM order_totals), 2) AS total_gross_profit,
    ROUND((SELECT SUM(order_rev - order_cogs) * 100.0 / SUM(order_rev) FROM order_totals), 1) AS gross_margin_pct,
    ROUND((SELECT AVG(order_rev) FROM order_totals), 2) AS mean_aov,
    ROUND((
        SELECT AVG(order_rev)
        FROM ranked_orders
        WHERE rn IN ((total_orders + 1) / 2, (total_orders + 2) / 2)
    ), 2) AS median_aov;


-- ---------------------------------------------------------------------
-- Q2: Monthly Revenue, Gross Profit, Margin % & MoM Growth
-- Concepts: CTE, Window Function LAG(), time-series trend
-- ---------------------------------------------------------------------
WITH monthly AS (
    SELECT
        STRFTIME('%Y-%m', o.order_date) AS order_month,
        COUNT(DISTINCT o.order_id) AS orders_count,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)), 2) AS net_revenue,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)
                  - oi.quantity * oi.unit_cost), 2) AS gross_profit,
        ROUND(AVG(oi.discount_pct), 1) AS avg_discount_pct
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'completed'
    GROUP BY order_month
)
SELECT
    order_month,
    orders_count,
    net_revenue,
    gross_profit,
    ROUND(gross_profit * 100.0 / net_revenue, 1) AS gross_margin_pct,
    avg_discount_pct,
    ROUND(
        (net_revenue - LAG(net_revenue) OVER (ORDER BY order_month)) * 100.0
        / LAG(net_revenue) OVER (ORDER BY order_month),
        1
    ) AS mom_rev_growth_pct
FROM monthly
ORDER BY order_month;


-- ---------------------------------------------------------------------
-- Q3: Category Profitability — H1 (Jan-Jun) vs H2 (Jul-Dec)
-- Concepts: CASE WHEN period bucketing, spotting hidden margin erosion
-- ---------------------------------------------------------------------
SELECT
    oi.category,
    CASE WHEN CAST(STRFTIME('%m', o.order_date) AS INTEGER) <= 6
         THEN 'H1 (Jan-Jun)'
         ELSE 'H2 (Jul-Dec)'
    END AS half_year,
    COUNT(DISTINCT o.order_id) AS orders_touching_cat,
    SUM(oi.quantity) AS units_sold,
    ROUND(AVG(oi.discount_pct), 1) AS avg_discount_pct,
    ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)), 2) AS net_revenue,
    ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)
              - oi.quantity * oi.unit_cost), 2) AS gross_profit,
    ROUND(
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)
            - oi.quantity * oi.unit_cost) * 100.0
        / SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)),
        1
    ) AS gross_margin_pct
FROM orders o
INNER JOIN order_items oi ON o.order_id = oi.order_id
WHERE o.order_status = 'completed'
GROUP BY oi.category, half_year
ORDER BY oi.category, half_year;


-- ---------------------------------------------------------------------
-- Q4: Discount Tier Impact on Gross Margin %
-- Concepts: CASE WHEN binning to quantify promo profitability threshold
-- ---------------------------------------------------------------------
WITH tiered AS (
    SELECT
        oi.category,
        CASE
            WHEN oi.discount_pct = 0 THEN '0% (Full Price)'
            WHEN oi.discount_pct <= 15 THEN '1-15%'
            WHEN oi.discount_pct <= 25 THEN '16-25%'
            ELSE '26%+ (Heavy Promo)'
        END AS discount_tier,
        CASE
            WHEN oi.discount_pct = 0 THEN 1
            WHEN oi.discount_pct <= 15 THEN 2
            WHEN oi.discount_pct <= 25 THEN 3
            ELSE 4
        END AS tier_order,
        oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0) AS line_rev,
        oi.quantity * oi.unit_cost AS line_cogs
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'completed'
)
SELECT
    discount_tier,
    COUNT(*) AS line_items,
    ROUND(SUM(line_rev), 2) AS net_revenue,
    ROUND(SUM(line_rev - line_cogs), 2) AS gross_profit,
    ROUND(SUM(line_rev - line_cogs) * 100.0 / SUM(line_rev), 1) AS gross_margin_pct
FROM tiered
GROUP BY discount_tier, tier_order
ORDER BY tier_order;


-- ---------------------------------------------------------------------
-- Q5: Top 2 Most Profitable Products in Each Category
-- Concepts: Window Function ROW_NUMBER() PARTITION BY
-- ---------------------------------------------------------------------
WITH product_perf AS (
    SELECT
        oi.category,
        oi.product_name,
        SUM(oi.quantity) AS units_sold,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)), 2) AS net_revenue,
        ROUND(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)
                  - oi.quantity * oi.unit_cost), 2) AS gross_profit,
        ROW_NUMBER() OVER (
            PARTITION BY oi.category
            ORDER BY SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)
                         - oi.quantity * oi.unit_cost) DESC
        ) AS cat_rank
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'completed'
    GROUP BY oi.category, oi.product_name
)
SELECT
    category,
    cat_rank,
    product_name,
    units_sold,
    net_revenue,
    gross_profit,
    ROUND(gross_profit * 100.0 / net_revenue, 1) AS gross_margin_pct
FROM product_perf
WHERE cat_rank <= 2
ORDER BY category, cat_rank;


-- ---------------------------------------------------------------------
-- Q6: Acquisition Channel Quality (Repeat Rate & Gross Profit / Buyer)
-- Concepts: Multi-step CTEs, customer-level aggregation
-- ---------------------------------------------------------------------
WITH customer_metrics AS (
    SELECT
        c.customer_id,
        c.acquisition_channel,
        COUNT(DISTINCT o.order_id) AS completed_orders,
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)) AS total_rev,
        SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)
            - oi.quantity * oi.unit_cost) AS total_profit,
        AVG(oi.discount_pct) AS avg_disc_pct
    FROM customers c
    INNER JOIN orders o ON c.customer_id = o.customer_id
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'completed'
    GROUP BY c.customer_id, c.acquisition_channel
)
SELECT
    acquisition_channel,
    COUNT(*) AS buying_customers,
    SUM(CASE WHEN completed_orders >= 2 THEN 1 ELSE 0 END) AS repeat_buyers,
    ROUND(SUM(CASE WHEN completed_orders >= 2 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS repeat_rate_pct,
    ROUND(AVG(completed_orders), 2) AS avg_orders_per_buyer,
    ROUND(AVG(avg_disc_pct), 1) AS avg_discount_pct,
    ROUND(AVG(total_rev), 2) AS rev_per_buyer,
    ROUND(AVG(total_profit), 2) AS profit_per_buyer
FROM customer_metrics
GROUP BY acquisition_channel
ORDER BY repeat_rate_pct DESC;


-- ---------------------------------------------------------------------
-- Q7: Monthly Cohort Retention Matrix (Months 0 through 4)
-- Concepts: MIN() OVER cohort assignment, month-index offset math
-- ---------------------------------------------------------------------
WITH customer_orders AS (
    SELECT
        o.customer_id,
        STRFTIME('%Y-%m', o.order_date) AS order_month,
        (CAST(STRFTIME('%Y', o.order_date) AS INTEGER) * 12
         + CAST(STRFTIME('%m', o.order_date) AS INTEGER)) AS month_num
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'completed'
    GROUP BY o.customer_id, order_month, month_num
),
with_cohort AS (
    SELECT
        customer_id,
        MIN(order_month) OVER (PARTITION BY customer_id) AS cohort_month,
        MIN(month_num) OVER (PARTITION BY customer_id) AS cohort_num,
        month_num - MIN(month_num) OVER (PARTITION BY customer_id) AS month_offset
    FROM customer_orders
),
cohort_sizes AS (
    SELECT cohort_month, cohort_num, COUNT(DISTINCT customer_id) AS cohort_size
    FROM with_cohort
    WHERE month_offset = 0
    GROUP BY cohort_month, cohort_num
),
max_month AS (
    SELECT MAX(month_num) AS latest_month_num FROM customer_orders
)
SELECT
    wc.cohort_month,
    cs.cohort_size,
    100.0 AS m0_pct,
    CASE WHEN cs.cohort_num + 1 <= mm.latest_month_num
         THEN ROUND(COUNT(DISTINCT CASE WHEN wc.month_offset = 1 THEN wc.customer_id END) * 100.0 / cs.cohort_size, 1)
         ELSE NULL END AS m1_pct,
    CASE WHEN cs.cohort_num + 2 <= mm.latest_month_num
         THEN ROUND(COUNT(DISTINCT CASE WHEN wc.month_offset = 2 THEN wc.customer_id END) * 100.0 / cs.cohort_size, 1)
         ELSE NULL END AS m2_pct,
    CASE WHEN cs.cohort_num + 3 <= mm.latest_month_num
         THEN ROUND(COUNT(DISTINCT CASE WHEN wc.month_offset = 3 THEN wc.customer_id END) * 100.0 / cs.cohort_size, 1)
         ELSE NULL END AS m3_pct,
    CASE WHEN cs.cohort_num + 4 <= mm.latest_month_num
         THEN ROUND(COUNT(DISTINCT CASE WHEN wc.month_offset = 4 THEN wc.customer_id END) * 100.0 / cs.cohort_size, 1)
         ELSE NULL END AS m4_pct
FROM with_cohort wc
INNER JOIN cohort_sizes cs ON wc.cohort_month = cs.cohort_month
CROSS JOIN max_month mm
WHERE wc.cohort_month <= '2025-11'
GROUP BY wc.cohort_month, cs.cohort_num, cs.cohort_size, mm.latest_month_num
ORDER BY wc.cohort_month;

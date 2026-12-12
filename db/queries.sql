-- KicksLedger dashboard queries (Day 3)
-- Run all: psql -d kicksledger -f db/queries.sql
-- Queries 1-5 work on the base tables so the joins are visible.
-- The views in 002_views.sql wrap the same logic for reuse.
--
-- Profit rule: sale_price - fee - shipping - purchase_price


-- 1. Profit by month
-- Every sale belongs to exactly one pair, so an inner JOIN keeps all sales.
SELECT
    date_trunc('month', s.sold_at)::date                         AS month,
    count(*)                                                     AS pairs_sold,
    sum(s.sale_price)                                            AS revenue,
    sum(s.sale_price - s.fee - s.shipping - p.purchase_price)    AS profit
FROM sales s
JOIN pairs p ON p.pair_id = s.pair_id
GROUP BY month
ORDER BY month;


-- 2. Profit by brand
-- Walk sales -> pairs -> models -> brands to get from a sale to its brand.
SELECT
    b.name                                                              AS brand,
    count(*)                                                            AS pairs_sold,
    sum(s.sale_price - s.fee - s.shipping - p.purchase_price)           AS profit,
    round(avg(s.sale_price - s.fee - s.shipping - p.purchase_price), 2) AS avg_profit_per_pair
FROM sales s
JOIN pairs  p ON p.pair_id  = s.pair_id
JOIN models m ON m.model_id = p.model_id
JOIN brands b ON b.brand_id = m.brand_id
GROUP BY b.name
ORDER BY profit DESC;


-- 3. Models that sold at least 3 pairs
-- WHERE filters rows before grouping; HAVING filters groups after counting.
SELECT
    b.name      AS brand,
    m.name      AS model,
    m.colorway,
    count(*)    AS pairs_sold
FROM sales s
JOIN pairs  p ON p.pair_id  = s.pair_id
JOIN models m ON m.model_id = p.model_id
JOIN brands b ON b.brand_id = m.brand_id
GROUP BY m.model_id, b.name, m.name, m.colorway
HAVING count(*) >= 3
ORDER BY pairs_sold DESC, brand, model;


-- 4. Inventory older than 60 days
-- Only pairs we still own and can sell. Oldest first: these need a price cut.
SELECT
    p.pair_id,
    b.name                         AS brand,
    m.name                         AS model,
    m.colorway,
    p.size,
    p.status,
    p.purchase_price,
    p.purchased_at,
    CURRENT_DATE - p.purchased_at  AS age_days
FROM pairs p
JOIN models m ON m.model_id = p.model_id
JOIN brands b ON b.brand_id = m.brand_id
WHERE p.status IN ('in_stock', 'listed')
  AND p.purchased_at < CURRENT_DATE - 60
ORDER BY age_days DESC;


-- 5. Best-selling models, ranked
-- RANK gives ties the same place and skips the next one (1, 2, 2, 4).
-- ROW_NUMBER always counts 1, 2, 3, 4; profit is the tie-breaker so the order is stable.
WITH model_sales AS (
    SELECT
        m.model_id,
        b.name                                                    AS brand,
        m.name                                                    AS model,
        m.colorway,
        count(*)                                                  AS pairs_sold,
        sum(s.sale_price - s.fee - s.shipping - p.purchase_price) AS profit
    FROM sales s
    JOIN pairs  p ON p.pair_id  = s.pair_id
    JOIN models m ON m.model_id = p.model_id
    JOIN brands b ON b.brand_id = m.brand_id
    GROUP BY m.model_id, b.name, m.name, m.colorway
)
SELECT
    RANK()       OVER (ORDER BY pairs_sold DESC)                AS sales_rank,
    ROW_NUMBER() OVER (ORDER BY pairs_sold DESC, profit DESC)   AS row_num,
    brand,
    model,
    colorway,
    pairs_sold,
    profit
FROM model_sales
ORDER BY sales_rank, profit DESC;


-- 6. Cumulative profit by month
-- The CTE totals each month; SUM(...) OVER (ORDER BY month) adds them up as a running total.
WITH monthly AS (
    SELECT
        date_trunc('month', s.sold_at)::date                      AS month,
        sum(s.sale_price - s.fee - s.shipping - p.purchase_price) AS profit
    FROM sales s
    JOIN pairs p ON p.pair_id = s.pair_id
    GROUP BY month
)
SELECT
    month,
    profit,
    sum(profit) OVER (ORDER BY month) AS cumulative_profit
FROM monthly
ORDER BY month;

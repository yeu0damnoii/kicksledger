-- KicksLedger views: reusable building blocks for the dashboard and the AI layer
-- Run after 001_schema.sql: psql -d kicksledger -f db/002_views.sql
--
-- Profit rule used everywhere:
--   profit = sale_price - fee - shipping - purchase_price

DROP VIEW IF EXISTS v_monthly_summary;
DROP VIEW IF EXISTS v_inventory_age;
DROP VIEW IF EXISTS v_pair_profit;

-- One row per sold pair, with names already joined in
CREATE VIEW v_pair_profit AS
SELECT
    s.sale_id,
    p.pair_id,
    b.name                                                  AS brand,
    m.model_id,
    m.name                                                  AS model,
    m.colorway,
    p.size,
    p.condition,
    c.name                                                  AS channel,
    p.purchased_at,
    s.sold_at,
    s.sold_at - p.purchased_at                              AS days_held,
    p.purchase_price,
    s.sale_price,
    s.fee,
    s.shipping,
    s.sale_price - s.fee - s.shipping - p.purchase_price    AS profit
FROM sales s
JOIN pairs    p ON p.pair_id    = s.pair_id
JOIN models   m ON m.model_id   = p.model_id
JOIN brands   b ON b.brand_id   = m.brand_id
JOIN channels c ON c.channel_id = s.channel_id;

-- One row per pair still owned and sellable (in stock or listed)
CREATE VIEW v_inventory_age AS
SELECT
    p.pair_id,
    b.name                        AS brand,
    m.name                        AS model,
    m.colorway,
    p.size,
    p.condition,
    p.status,
    p.purchase_price,
    p.purchased_at,
    CURRENT_DATE - p.purchased_at AS age_days
FROM pairs p
JOIN models m ON m.model_id = p.model_id
JOIN brands b ON b.brand_id = m.brand_id
WHERE p.status IN ('in_stock', 'listed');

-- One row per calendar month that has at least one sale
CREATE VIEW v_monthly_summary AS
SELECT
    date_trunc('month', sold_at)::date AS month,
    count(*)                           AS pairs_sold,
    sum(sale_price)                    AS revenue,
    sum(purchase_price)                AS cost,
    sum(fee + shipping)                AS fees_and_shipping,
    sum(profit)                        AS profit,
    count(*) FILTER (WHERE profit < 0) AS loss_sales
FROM v_pair_profit
GROUP BY date_trunc('month', sold_at);

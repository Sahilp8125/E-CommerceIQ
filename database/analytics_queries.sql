-- PostgreSQL examples. Bind values using SQLAlchemy or your SQL client's parameter facility.
-- Resolve :company_id against company access before executing a query.

-- Monthly sales and signed profit. Status-less lines retain reported sales.
WITH lines AS (
    SELECT o.order_date, o.order_code, i.quantity, i.sales, i.shipping_cost,
           COALESCE(i.cogs, i.unit_cost * i.quantity) AS cogs,
           COALESCE(i.profit, CASE WHEN i.shipping_cost IS NOT NULL AND i.other_expenses IS NOT NULL
              THEN i.sales - COALESCE(i.cogs, i.unit_cost * i.quantity)
                   - i.shipping_cost - i.other_expenses END) AS profit
    FROM sales_order_items AS i
    JOIN sales_orders AS o ON o.id = i.order_id AND o.company_id = i.company_id
    WHERE i.company_id = :company_id AND o.order_date BETWEEN :start_date AND :end_date
      AND (o.status IS NULL OR o.status NOT IN ('Cancelled', 'Returned'))
)
SELECT DATE_TRUNC('month', order_date)::date AS month,
       SUM(sales) AS recognized_sales,
       COUNT(DISTINCT order_code) AS recognized_orders,
       SUM(quantity) AS units,
       CASE WHEN COUNT(cogs) = COUNT(*) THEN SUM(cogs) END AS cogs,
       SUM(profit) AS signed_profit,
       CASE WHEN COUNT(profit) > 0 THEN COALESCE(SUM(-profit) FILTER (WHERE profit < 0), 0) END AS loss,
       CASE WHEN COUNT(profit) = COUNT(*) THEN 100 * SUM(profit) / NULLIF(SUM(sales), 0) END AS margin_percent
FROM lines
GROUP BY 1
ORDER BY 1;

-- Period purchase expenditure. Purchase spend is not COGS.
SELECT DATE_TRUNC('month', o.purchase_date)::date AS month,
       SUM(i.amount + COALESCE(i.charges, 0)) AS expenditure,
       COUNT(DISTINCT o.purchase_code) AS purchases, SUM(i.quantity) AS quantity
FROM purchase_order_items AS i
JOIN purchase_orders AS o ON o.id = i.order_id AND o.company_id = i.company_id
WHERE i.company_id = :company_id AND o.purchase_date BETWEEN :start_date AND :end_date
GROUP BY 1
ORDER BY 1;

-- Reported profit coverage by product.
SELECT p.code, p.name, COUNT(*) AS recognized_lines, COUNT(i.profit) AS reported_lines,
       SUM(i.profit) AS reported_profit
FROM sales_order_items AS i
JOIN sales_orders AS o ON o.id = i.order_id AND o.company_id = i.company_id
JOIN products AS p ON p.id = i.product_id AND p.company_id = i.company_id
WHERE i.company_id = :company_id AND o.order_date BETWEEN :start_date AND :end_date
  AND (o.status IS NULL OR o.status NOT IN ('Cancelled', 'Returned'))
GROUP BY p.id, p.code, p.name
ORDER BY reported_profit DESC NULLS LAST;

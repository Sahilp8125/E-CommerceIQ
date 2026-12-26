# E-CommereceIQ database table and screen guide

## Open the connected database

In DB Browser for SQLite, choose Open Database and select the file below.

```text
C:\Users\admin\OneDrive\Desktop\Sahil New Project\instance\commerceiq.db
```

Select a table in Browse Data to inspect its rows. Use Execute SQL for the queries at the end of this guide. Monetary figures use the selected company's currency, currently INR for the project companies.

## What each table stores and where it appears

| Database table | Data stored and important fields | Where to see it in E-CommereceIQ |
| --- | --- | --- |
| companies | Company name, code, currency, industry, contact details, active status and sample flag | Company Management, company selector, company details and Company Comparison |
| roles | Built-in role code and display name | Roles and Permissions, role selector in User Management. Application permissions are defined in app/permissions.py |
| users | Name, email, username, password hash, role, active status, last login and session version | User Management, My Profile and sign-in. Passwords are managed through the application |
| user_company_access | user_id and company_id assignments | Company assignment in User Management. Determines the companies an account can access |
| categories | Company-specific category name | Products, Product Categories, category filters, category sales and profit charts |
| subcategories | Company-specific subcategory name and category_id | Product Categories, product details, subcategory filters and performance charts |
| products | Product code, name, category_id, subcategory_id and active flag | Products, product details, Product Analytics, product filters and transaction descriptions |
| customers | Customer code, optional name and segment | Customer Analytics, customer segment charts and transaction details. Analytical charts use customer references |
| sales_orders | One header per company and source order code. Stores order_date, ship_date, customer_id, country, state, region, city, market, status, payment, priority and ship_mode | Sales Transactions and its detail screen. Also supplies dates, district, village, status, shipping and payment dimensions to dashboards |
| sales_order_items | Individual products in an order. Stores order_id, product_id, quantity, sales, profit, discount, unit_price, unit_cost, cogs, shipping_cost, other_expenses, rating and line identifiers | Sales Transactions, Executive Dashboard, Sales Analytics, Profit and Loss, Product Analytics, Customer Analytics, geographic summaries and reports |
| purchase_orders | Purchase code, purchase_date, supplier and payment_status | Purchase Transactions and its detail screen, supplier analysis and purchase date filters |
| purchase_order_items | Products on a purchase. Stores order_id, product_id, quantity, unit_cost, amount and charges | Purchase Transactions, Purchase Analytics and purchase expenditure KPI |
| returns | Return code, source order_code, product_id, return_date, quantity and optional refund | Returns and Refunds, product return history and returned-order measures |
| inventory | Product snapshot_date, opening, purchased, sold, returned, adjustment, reorder_level and unit_cost | Inventory, available stock, stock status and valuation |
| import_batches | Uploaded filename, dataset kind, file fingerprint, worksheet, mode, company, sample flag and JSON metrics | Imports & Data Quality, batch results and upload history reports |
| import_errors | batch_id, source row_number, field, original value, error message and suggested correction | Validation error CSV downloaded from an import batch. Import review also shows validation errors before confirmation |
| audit_logs | User, company, action, module, record identifier, timestamp and result | Audit Logs. Direct DB Browser edits bypass the application's audit logging |
| application_settings | Setting key and value. Currently supports announcement | Application Settings and the header notification dropdown |
| login_attempts | Hashed rate-limit key, attempt count and expiry | Used internally during sign-in. There is no ordinary data-management screen |
| alembic_version | Current database migration revision | Used internally by database migrations. Inspect with the Flask db current command |

## Maharashtra geography fields

| Visible meaning | Database column | Example |
| --- | --- | --- |
| Country | sales_orders.country | India |
| State | sales_orders.state | Maharashtra |
| District | sales_orders.region | Satara, Pune or Kolhapur |
| Village / town | sales_orders.city | Umbraj, Loni Kalbhor or Hupari |
| Market | sales_orders.market | Maharashtra |

These fields drive District and Village Analytics and the dashboard filters. The examples include villages and towns. An order header applies to every product line in that order.

## Which field to edit for a visible change

| Desired change | Edit this field | Check this screen |
| --- | --- | --- |
| Change a sale amount | sales_order_items.sales | Sales Transactions, Executive Dashboard and Sales Analytics |
| Change reported profit | sales_order_items.profit | Profit and Loss and net profit KPI |
| Change units sold | sales_order_items.quantity | Sales Transactions and units KPI |
| Move an order to Pune | sales_orders.region | District and Village Analytics, with Pune selected |
| Change the village | sales_orders.city | Village / town filter and summary |
| Change an order's reporting date | sales_orders.order_date | Monthly sales chart and date-filtered dashboard |
| Cancel an order | sales_orders.status = Cancelled | Order Analytics and recognized sales totals |
| Rename a product | products.name | Products and product labels in transactions and charts |
| Change purchase expenditure | purchase_order_items.amount or charges | Purchase Transactions and Purchase Analytics |
| Change available stock | inventory.opening, purchased, sold, returned or adjustment | Inventory |
| Change notification text | application_settings.value where key = announcement | Header notification dropdown after loading the page |

Changing sales does not rewrite an explicitly stored reported profit or unit price. If you correct related financial fields, update each supplied value consistently. COGS uses an explicit cogs value first, with unit_cost multiplied by quantity as a fallback.

## How records connect

- sales_order_items.order_id refers to sales_orders.id. The source order label is sales_orders.order_code.
- sales_order_items.product_id refers to products.id. The source SKU is products.code.
- purchase_order_items.order_id refers to purchase_orders.id.
- products.category_id and subcategory_id refer to the corresponding catalog records.
- company_id identifies the owning company across business tables. Use IDs belonging to the same company when linking records.
- batch_id refers to import_batches.id and traces imported records to their upload.
- user_company_access connects a user to an allowed company.

## Saving and automatic refresh

1. Edit a value in DB Browser and click Write Changes.
2. Keep the matching company and reporting filters selected in E-CommereceIQ.
3. Dashboards and comparison pages check for fresh data about every five seconds while visible. Refresh pauses while a filter field has focus.
4. Transaction lists check for changes about every five seconds. Refresh pauses during field editing or while bulk selections are checked.
5. Other pages, including administration and record details, show saved data on their next page load.
6. A saved application edit or confirmed import writes directly to this database. Refresh Browse Data in DB Browser to view those changes.

## Why a database amount may differ from a KPI

The transaction list shows raw supplied values. Sales KPIs exclude Cancelled and Returned orders. Orders with missing status use reported sales, and pending orders are recognized by the current project rule. Filters also restrict the company, date and selected dimensions. A NULL financial value represents unavailable information. Purchase expenditure is separate from COGS. Refund records are tracked separately and do not automatically subtract from supplied sales amounts.

## Queries to run in Execute SQL

Find the company IDs first.

```sql
SELECT id, name, currency FROM companies ORDER BY id;
```

View sales lines with product names and geographic fields. Replace company 1 with your chosen company's ID.

```sql
SELECT i.id AS sale_line_id, o.order_code, o.order_date,
       p.code AS product_code, p.name AS product_name,
       o.region AS district, o.city AS village_or_town,
       i.quantity, i.sales, i.profit, o.status
FROM sales_order_items AS i
JOIN sales_orders AS o
  ON o.id = i.order_id AND o.company_id = i.company_id
JOIN products AS p
  ON p.id = i.product_id AND p.company_id = i.company_id
WHERE i.company_id = 1
ORDER BY o.order_date DESC, i.id DESC
LIMIT 100;
```

Summarize recognized sales and reported profit by district and village.

```sql
SELECT o.region AS district, o.city AS village_or_town,
       COUNT(DISTINCT o.id) AS recognized_orders,
       SUM(i.quantity) AS units,
       ROUND(SUM(i.sales), 2) AS sales_inr,
       ROUND(SUM(i.profit), 2) AS reported_profit_inr
FROM sales_order_items AS i
JOIN sales_orders AS o
  ON o.id = i.order_id AND o.company_id = i.company_id
WHERE i.company_id = 1
  AND o.country = 'India' AND o.state = 'Maharashtra'
  AND (o.status IS NULL OR o.status NOT IN ('Cancelled', 'Returned'))
GROUP BY o.region, o.city
ORDER BY district, village_or_town;
```

The reported profit query sums the stored profit field. The dashboard can additionally calculate profit for lines that have complete cost and expense inputs.

Inspect purchase expenditure.

```sql
SELECT o.purchase_code, o.purchase_date, o.supplier,
       p.name AS product, i.quantity, i.unit_cost,
       i.amount, i.charges,
       i.amount + COALESCE(i.charges, 0) AS expenditure_inr
FROM purchase_order_items AS i
JOIN purchase_orders AS o
  ON o.id = i.order_id AND o.company_id = i.company_id
JOIN products AS p
  ON p.id = i.product_id AND p.company_id = i.company_id
WHERE i.company_id = 1
ORDER BY o.purchase_date DESC
LIMIT 100;
```

Use the application for passwords, user permissions and new linked transactions so its validation and audit logging run. Direct database changes become visible to the application after saving, including changes that bypass those validations.


## Revised permissions and current sample files

Permanent deletion is exclusive to Super Admin for transaction rows, users, companies, import history, products, categories and subcategories. Backend routes enforce the restriction even if another role submits a delete URL directly. Company Admin can still archive products. Direct database access through an external editor is governed by access to the file.

Use the current Upload Excel Files package with 16 products, 576 purchase lines, 3,104 sales lines, 127 returns and 16 inventory snapshots. Import the numbered files into the same company. Records is the source worksheet for four datasets, and Cleaned_data is the sales source. Expected Results.xlsx is a reconciliation workbook.

The application is E-CommereceIQ, and the configured local address is http://127.0.0.1:5001. Run .\.venv\Scripts\python run.py from the VS Code project terminal or use Ctrl+Shift+B to launch its configured task. The terminal must remain open while the server is running.

The geography fields are country = India, state = Maharashtra, region = District and city = Village / town. District examples are Satara, Pune and Kolhapur. Locality examples include both villages and towns.

Dashboard polls run about every five seconds when visible and not editing a filter. Saved transaction list changes can trigger a reload. A database write lock requires saving intended DB Browser edits and closing its active database tab before application writes can proceed.

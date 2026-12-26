# Database design and business definitions

## Data dictionary

All company business records carry a company foreign key. Store money as `NUMERIC(18,4)`, line discounts as a fractional decimal, transaction dates as `DATE`, and audit timestamps in UTC. Created and modified fields record the actor when a signed-in user makes a change.

| Table | Purpose and important keys |
| --- | --- |
| `companies` | Company name, code, currency, contacts, industry, sample flag and status. Company code is unique. |
| `roles` | Four built-in application role codes. |
| `users` | Email and username, password hash, role, active flag, session revision and last login. |
| `user_company_access` | Assignment with a composite user and company primary key. |
| `categories`, `subcategories` | Company product hierarchy. Category name and category-subcategory combinations are unique within a company. |
| `products` | Company-specific SKU, category and subcategory references, product display name and active flag. |
| `customers` | Company-specific customer reference, optional name and segment. |
| `sales_orders` | Source order code, date, ship date and geography, status, payment, priority and customer. |
| `sales_order_items` | Product, stable line key, units, sales, discount, costs, expenses and reported profit. |
| `purchase_orders`, `purchase_order_items` | Purchase code, date, supplier, payment status, product, purchased units, price, amount and additional charges. |
| `returns` | Return identifier, source order code, product, date, quantity and optional reported refund. |
| `inventory` | Product snapshot date, opening stock and movements, reorder threshold and optional unit cost. |
| `import_batches`, `import_errors` | Source file fingerprint, worksheet, mode, data-quality results and validation corrections. |
| `audit_logs` | Actor, company, action, module, record and UTC timestamp. |
| `application_settings` | Administrator-managed workspace announcement. |
| `login_attempts` | Expiring rate-limit counters keyed by hashed IP and account identifiers. |

The schema indexes company, order dates and foreign keys used in tenant joins. Sales/purchase line identity, inventory dates and return identifiers have tenant-specific uniqueness constraints. SQLAlchemy generates bound parameters.

The migrations enable PostgreSQL row-level security on app tables and revoke any database table grants for public client roles. In a Supabase setup the server connects as the PostgreSQL table-owning role, while E-CommereceIQ performs tenant authorization before every business query. Supabase explains how row-level security and grants combine for exposed tables in its [RLS guide](https://supabase.com/docs/guides/database/postgres/row-level-security).

See the [ER diagram](architecture.md#entity-relationships), [SQL schema](../database/schema.sql), [seed SQL](../database/seed.sql) and [analytics query examples](../database/analytics_queries.sql).

## Mapping and import methodology

1. For XLSX, the importer prefers **Cleaned_data** and offers source worksheets. KPI, Pivot tables and Dashboard are excluded. CSV uses its first record as the header and supports comma, semicolon or tab delimiters.
2. Headers are case-folded and separators are normalized. Aliases map variants like `Customer name`, `Sub_category`, `Units Sold`, `Revenue`, `Order Priority` and `Net Profit`.
3. The validator trims text, converts dates and decimals, normalizes status and payment values, validates quantity, discount, shipping cost, rating and order/ship date order, and records original values in correction reports.
4. Required fields depend on dataset type. Missing optional financial fields stay NULL. For purchase rows, an amount may be derived from an explicit unit cost and quantity. For stock, all five components must be present, including explicit zeros.
5. A stable order and line identifier allows a corrected file to update an existing line. Without a line ID, a fingerprint of normalized row values deduplicates exact matches. A changed anonymous line can represent a new line, so supply line identifiers for updates.
6. Append refuses matching lines. Skip inserts unmatched lines. Update updates matches and inserts new lines. Replace requires a checked confirmation, an error-free dataset and at least one valid row. Product replacement archives omitted products to preserve historical transaction references.
7. Within one transaction, the importer serializes company mutations, records a batch, maintains normalized references, inserts lines in blocks, stores validation errors and saves actual import metrics. Repeated identical files and worksheets are detected within the selected company and dataset.

Import completeness is populated mapped cells divided by mapped cells in nonblank rows. It measures the source shape before filtering invalid or duplicate rows. Validation report row numbers refer to the logical spreadsheet or CSV record number, with the header at row 1.

## KPI definitions

| KPI | Formula and handling |
| --- | --- |
| Recognized sales | Sum of provided line sales for statuses other than Cancelled or Returned. When status is missing, use reported sales and disclose the missing status. A blank status is distinct from a cancelled order. |
| Orders | Distinct order codes within the company and selected scope, including known cancelled and returned orders. |
| Units sold | Sum of quantity on recognized lines. |
| Purchase expenditure | Sum of purchase line amounts plus separately entered additional charges. Date and catalog filters apply. Sales-specific dimensions leave expenditure unavailable. |
| COGS | Explicit line COGS or unit cost × quantity on recognized sales. The total is reported when every recognized line has a cost. |
| Gross profit | Recognized sales − complete COGS. |
| Net profit | Sum of signed profit. Use provided profit when available. For other lines use recognized sales − COGS − shipping − other expenses only when all inputs exist. Covered-line counts distinguish reported, calculated and partial profit. |
| Positive profit | Sum of the positive covered line profits. |
| Total loss | Absolute sum of the negative covered line profits. Product loss rankings use negative net product profit, consistent with the product grouping. |
| Profit margin | Net profit ÷ recognized sales × 100 with complete profit coverage and nonzero sales. |
| Average discount | Mean of known individual line discounts, presented as a percentage. |
| Average order value | Recognized sales ÷ distinct recognized orders. |
| Customers and products | Distinct company customer or product IDs on matching order lines. Customer charts use internal pseudonymous labels. |
| New and repeat customers | Earliest recognized customer order in the selected scope, and customers with more than one recognized order in scope, respectively. |
| Shipping cost and duration | Sum and average of known line shipping charges. Shipping duration is averaged across distinct orders that have a ship date. |
| Sales growth | Percentage change against the immediately preceding equal-length reporting interval when a comparable baseline exists. |
| Delivered and cancelled | Distinct orders with each status. Rates divide by distinct orders in scope when status coverage exists. |
| Returned | Distinct in-scope orders marked Returned or linked to an in-scope return. Returns are tracked separately from reported sales amounts. |
| Available stock | Opening stock + purchases − sold units + returns + adjustments from the same complete snapshot. |
| Inventory valuation | Available stock × reported unit cost when both are known. |
| Financial year | April 1 through March 31. The entered year is the starting year. |

A discount is descriptive when a recognized sales amount is already provided. Likewise, a refund is reported separately from recognized sales. Fully returned orders are excluded by order status. Partial returns are available in the returns detail and do not automatically subtract from the source's net sales. Reconcile the source’s partial-refund treatment before using it for financial reporting.

## Report scope

CSV and Excel record exports follow the record filters. Summary dashboards limit high-cardinality series and groups for readability. PDF and print detailed reports cap the displayed detail at 250 rows. Company comparison keeps monetary series and sales rankings within currency.

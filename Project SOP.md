# E-CommereceIQ operating procedure

## 1. Purpose and daily workflow

Use this guide to operate the local application, add business data, check where results appear, and troubleshoot common problems. Company names identify generated project workspaces. Currency is INR. The geography uses India, Maharashtra, Satara, Pune and Kolhapur, with villages and towns under each district.

Follow this sequence for a new company: create company, assign users, add product information, load sales and other available datasets, validate the import, check the dashboard and export a report. For an existing company, select its name before adding or analysing records.

## 2. Start and stop the project

Open the project folder in VS Code. Choose Terminal, then New Terminal, using PowerShell. Run the commands below.

```powershell
cd "C:\Users\admin\OneDrive\Desktop\Sahil New Project"
$env:PORT="5001"
.\.venv\Scripts\python run.py
```

Open http://127.0.0.1:5001. If the app is already running there, open that URL. Stop the server you started with Ctrl+C in its terminal. If port 5001 is occupied by another application, select a free port and open the matching URL.

For a fresh installation, run setup.bat first. This installs dependencies and migrates the database. The existing project is already initialized. Starting the app does not require recreating its database.

## 3. Sign in and understand permissions

Enter your assigned email and password on the login page. The following named project accounts were configured for this project. Their initial shared password is Commerce@123, subject to any later password changes.

| Person | Email | Role | Allowed work |
| --- | --- | --- | --- |
| Sahil Pawar | sahil.pawar@commerceiq.test | Super Admin | All companies, administration, imports, comparison and reports |
| Harsh Sawant | harsh.sawant@commerceiq.test | Company Admin | Amazon project data, uploads and management of its analysts and viewers |
| Suyash Kadam | suyash.kadam@commerceiq.test | Company Analyst | Amazon project analytics, transaction details and reports |
| Kshitij Kale | kshitij.kale@commerceiq.test | Company Viewer | Amazon project executive, sales, product and insight dashboards |

Use the profile dropdown in the top right for My Profile, Change Password and Sign out. Account management and company assignments control which menus appear. A missing menu can be an intentional role restriction.

## 4. Add a company

1. Sign in as Super Admin and open Administration > Company Management.
2. Click Add company. Enter a name, a unique company code and currency INR. Add contact details when available.
3. Keep Active selected. Select Project company when the records are generated.
4. Save company. Review its details and select it from the header company selector.

The company appears in Company Management and the company selector. Company Comparison can include it once data is loaded. Data is stored in companies. A newly created company has empty analytics until records are added.

## 5. Add and assign users

1. Open Administration > User Management and click Add user.
2. Enter name, dummy or authorized email, optional username, role and company. Use a password of at least 12 characters when creating a new account through this form.
3. Keep the account Active and save it.
4. Sign in with that user to check the assigned company and available menus.

User details are stored in users, and company assignments in user_company_access. Super Admin has global access. Company Admin can create and manage restricted analysts and viewers within its authorized scope. Roles and Permissions displays the built-in matrix. Changing a role name directly in the database does not define new application permissions.

## 6. Decide where to add data

| Data you want to add | Where to add it | Main database tables | Where the result appears |
| --- | --- | --- | --- |
| Product names, codes and categories | Products > Add record, Product Categories, or Upload Data > Product master | products, categories, subcategories | Products, product filters, Product Analytics |
| Sales order and product lines | Sales Transactions > Add record or Upload Data > Sales and orders | sales_orders, sales_order_items, products, customers | Sales Transactions, executive and sales dashboards, profit and product analysis |
| Supplier purchases | Purchase Transactions > Add record or Upload Data > Purchase transactions | purchase_orders, purchase_order_items | Purchase Transactions, Purchase Analytics, purchase expenditure KPI |
| Returns and refund amounts | Returns and Refunds > Add record or Upload Data > Returns and refunds | returns | Return list, product return history, returned-order measures |
| Stock balances and movements | Inventory > Add record or Upload Data > Inventory | inventory | Available stock, reorder status and valuation in Inventory |
| Customer identity and segment | Customer fields in a sales record or sales import | customers, sales_orders | Customer Analytics and segment filters |
| District and village | Geography fields in a sales order or sales import | sales_orders | District and Villages and global dashboard filters |
| Workspace announcement | Administration > Application Settings | application_settings | Header notification dropdown |

## 7. Upload an Excel or CSV file

1. Choose the receiving company in the header. Open Data Management > Upload Data.
2. Select the company and dataset type. Download the corresponding template if you need column headings.
3. Browse or drag in an XLSX or CSV file. Mark it as project data when appropriate.
4. Continue to mapping. For the sales sample choose Cleaned_data. Review the preview of the first 20 rows.
5. Check that each required target field maps to the correct source column. A product ID is the source SKU. An order ID can appear on several lines.
6. Select the import mode and click Validate records. Review valid, invalid, duplicate and existing-row counts.
7. Download validation errors when present. Correct the source values or mappings. Validate again before confirming.
8. Click Confirm import. Review the resulting batch counts and open the matching dashboard.

Validation alone does not save business records. Confirmation saves the accepted records. Invalid rows are recorded in the batch errors when valid rows are imported. The configured upload limit is 50 MB by default. Known KPI, Pivot tables and Dashboard worksheets are excluded from source transaction selection.

## 8. Choose an import mode

| Mode | Use it when | Expected behaviour |
| --- | --- | --- |
| Append | All source line identifiers are new | Refuses matching stored lines |
| Skip duplicates | A file overlaps prior imports | Adds unmatched rows and counts stored matches as skipped |
| Update | Correcting records with stable order and line IDs | Updates matches and inserts new rows |
| Replace | Replacing the selected dataset for the company | Requires confirmation, at least one valid row and no validation errors |

An identical file and worksheet already imported into the same company and dataset are blocked. For a correction, save a revised source file and preserve order and line identifiers. Without a stable line ID, a changed row can be interpreted as a new line. Product replacement archives omitted products so historical relationships can remain valid.

## 9. Required fields by dataset

| Dataset | Required fields | Additional conditions |
| --- | --- | --- |
| Sales and orders | order_id, order_date, product_id, quantity, sales | quantity is a positive integer. Sales is non-negative. Use line_id for stable corrections |
| Product master | product_id, product_name | Include category and subcategory when available |
| Purchase transactions | purchase_id, purchase_date, product_id, quantity | Supply amount or both unit_cost and quantity |
| Returns and refunds | return_id, order_id, return_date, product_id, quantity | Refund amount can remain unavailable |
| Inventory | product_id, snapshot_date | Stock calculation requires opening, purchased, sold, returned and adjustment, including explicit zeros |

Use dates such as 2026-01-15. A discount can be 0.15 or 15%. Missing profit, cost and payment information should stay blank when unavailable. Negative reported profit represents a loss and is accepted. Shipping cost must be non-negative.

## 10. Enter Maharashtra geography

| Meaning in the app | Import column / database field | Example |
| --- | --- | --- |
| Country | country | India |
| State | state | Maharashtra |
| District | region | Satara, Pune, Kolhapur |
| Village / town | city | Umbraj, Loni Kalbhor, Hupari |
| Market | market | Maharashtra |

The project localities include villages and towns. Open Business Analytics > District and Villages to see summaries. Select More filters to choose State, District and Village / town. Apply filters to recalculate the matching values. Check the company selector before comparing results.

## 11. Use the supplied project workbooks

The sample files are under sample_data/Maharashtra in the project folder. Maharashtra Sales Project.xlsx contains 120 sale lines in Cleaned_data, plus a raw source summary in Dashboard. Separate sales.xlsx, products.xlsx, purchases.xlsx, returns.xlsx and inventory.xlsx show the five input types.

For an isolated rehearsal, create a new project company with INR currency. Import products.xlsx first if you want the catalog available before transactions. Import sales, purchases, returns and inventory into that same company. The sample files provide subsets of independently generated project records, so they are suitable for workflow project workflows. Their balances do not establish a reconciled accounting ledger.

The existing seeded workspaces may already contain the sample line IDs. Skip mode can therefore insert zero lines. Use a fresh company when showing an initial import. Compare raw source summaries against raw exported transactions. Dashboard sales exclude Cancelled and Returned order amounts.

## 12. Add, edit and delete individual records

1. Open Sales Transactions, Purchase Transactions, Products, Inventory or Returns and Refunds.
2. Click Add record, enter the required fields and save. Use matching product codes to connect related datasets.
3. Find an existing record with search or date filters. Click View, then Edit to correct it.
4. Review changes and save. Only Super Admin can permanently delete records. Authorized Company Admin accounts can archive products, which retains historical relationships.

Changes to shared order fields, such as order date, shipping mode, customer or status, affect all lines on that order. The order or purchase ID must stay the same when editing a line. Only Super Admin can select visible rows for bulk deletion on supported transaction lists and must confirm the action.

## 13. Read dashboards and summaries

| Screen | What to examine | What source data supports it |
| --- | --- | --- |
| Executive Dashboard | Sales, orders, signed profit, margin and extended KPIs | Recognized sales lines, order headers and available purchase data |
| Sales Analytics | Time trends, top and low sellers, category and market contributions | Sales dates, amounts and product dimensions |
| Purchase Analytics | Supplier spending, purchased quantity and unit price trends | Purchase headers and lines |
| Profit and Loss | Positive contributions, negative contributions, net profit, gross profit and cost coverage | Reported profit or complete cost and expense inputs |
| Product Analytics | Product rankings by sales, units and profit | Product catalog joined to sales lines |
| Customer Analytics | Customer references, new and repeat buyers, segment distribution | Company-specific customers and their orders |
| District and Villages | District, village, state, country and market performance | Order geography |
| Order Analytics | Delivered, pending, cancelled, returned and order priority | Order status and linked returns |
| Shipping and Payment | Dispatch timing, shipping charges, modes and payment mix | Ship dates, costs, shipping modes and payment values |
| Smart Business Insights | Observed extremes and suggested actions | Actual filtered records and coverage |
| Company Comparison | Same-period company measures and monetary ranking within currency | Authorized company records |

Select a date range and Apply filters. More filters offers year, month, quarter, financial year and available dimensions. Financial year 2025 starts on 1 April 2025. Group by changes the time interval shown in charts. Reset clears the analytical filters. Supported category clicks filter the data. Charts resize to the window and have mouse zoom disabled. Use the chart download button for an image.

## 14. Understand financial results

Recognized sales exclude Cancelled and Returned orders. The current project rule includes Pending orders. With missing status, the app uses reported sales. Total orders counts distinct orders in scope, including cancellations and returns. Average order value divides recognized sales by distinct recognized orders.

Reported profit takes precedence over a calculated amount. When profit is absent, calculation requires sales, COGS or unit cost, shipping cost and other expenses. COGS totals and profit margins require the corresponding complete coverage. Missing financial information can display N/A. Do not enter zero merely to make a metric appear.

Purchase expenditure includes purchases that may remain unsold. It is separate from COGS. Discounts describe the supplied line amount and are not deducted again. Refund records do not automatically subtract from source sales. Check source conventions for partial returns before interpreting net revenue.

## 15. Generate and export reports

1. Open Reports > Generate Reports as an authorized administrator or analyst.
2. Select the report type, company and reporting period. Apply the dimensions needed for the report.
3. Choose Excel, CSV, PDF or Print report. Open the downloaded file and check its company, currency and period.
4. For line-level reconciliation, open Export Data or the Export menu on a transaction list.

PDF and print detail are limited to the first 250 rows. Grouped reports and charts also have display limits. Use CSV or Excel transaction exports for large record-level checks. A comparison report requires Super Admin access. Viewer accounts cannot download reports.

## 16. Use the direct local database

The application and DB Browser share this file.

```text
C:\Users\admin\OneDrive\Desktop\Sahil New Project\instance\commerceiq.db
```

1. In DB Browser for SQLite, choose Open Database and select the file.
2. Choose Browse Data, select a table and locate the row. Consult Database Table Guide.pdf for field-to-screen mappings.
3. Edit a business value and click Write Changes. Keep linked company, order and product identifiers consistent.
4. In E-CommereceIQ, check the matching company and reporting filters. Visible dashboards refresh about every five seconds. Transaction lists check for changes on the same interval.
5. If editing a filter field or selecting bulk rows, finish the interaction to allow refresh. Administration and detail pages show current values when loaded again.
6. After saving a record or confirming an import in the app, refresh Browse Data in DB Browser to see the database result.

If DB Browser has a pending write transaction, it can lock the database and prevent application writes or sign-in. Save the intended changes and close the active database tab to release it. Direct edits bypass the application validation and audit entries. Use the application to manage passwords, access assignments and new linked transactions.

## 17. Inspect SQL summaries

Choose Execute SQL in DB Browser and run a read-only query. Example SQL is available in sample_data/Maharashtra/Maharashtra Queries.sql. Find the intended company ID first.

```sql
SELECT id, name, currency FROM companies ORDER BY id;
```

The following summary selects recognized sales for company 1.

```sql
SELECT o.region AS district, o.city AS village_or_town,
       COUNT(DISTINCT o.id) AS recognized_orders,
       ROUND(SUM(i.sales), 2) AS sales_inr,
       ROUND(SUM(i.profit), 2) AS reported_profit_inr
FROM sales_order_items AS i
JOIN sales_orders AS o
  ON o.id = i.order_id AND o.company_id = i.company_id
WHERE i.company_id = 1
  AND o.state = 'Maharashtra'
  AND (o.status IS NULL OR o.status NOT IN ('Cancelled', 'Returned'))
GROUP BY o.region, o.city
ORDER BY district, village_or_town;
```

The profit column above sums stored reported profit. The dashboard may additionally calculate profit on lines with complete inputs. Match the same dates, company, dimensions and recognition rules when comparing totals.

## 18. Review import quality, audit and settings

After importing, open Imports & Data Quality and select the batch. Check inserted, updated, skipped and invalid counts. Download the validation error CSV and correct its named source rows. Completeness measures populated mapped cells, while invalid counts measure failed validation. A high completeness score does not guarantee valid values.

Super Admin can open Audit Logs to inspect recorded login, company, user, import, record and report actions. Direct database edits are outside this history. Application Settings controls the announcement displayed by the notification dropdown. My Profile and Change Password are available in the top-right profile menu.

## 19. Resolve common problems

| What happens | What to check | Action |
| --- | --- | --- |
| Login fails | Email, password, active account and rate limit | Enter assigned credentials or ask the administrator to reset the password. Wait after repeated failed attempts |
| Login or save returns an error while DB Browser is open | Pending database write transaction | Save intended changes with Write Changes and close the database tab, then retry |
| Dashboard is empty | Active company, dates, dimensions and imported records | Reset filters and inspect Sales Transactions |
| Financial KPI shows N/A | Cost, profit or expense inputs and coverage | Supply genuine missing inputs or retain N/A |
| Repeated file is blocked | File and worksheet fingerprint | Use its existing batch result. For corrections, revise the source and preserve stable line IDs |
| Import inserts zero rows | Existing IDs and Skip mode | Check skipped counts or test with a fresh company |
| Some rows are rejected | Error CSV and required mapping | Correct dates, values or mappings and validate again |
| New DB edit is absent from a chart | Write Changes, company, status and filters | Save the edit, finish filter interaction and wait for refresh |
| Loader remains visible | Server response or connection | Allow the request to finish. Review the terminal error and retry after resolving it |
| New theme, name or controls are absent | Cached browser assets | Press Ctrl+F5 |
| Port is occupied | Existing server process | Open the running app or choose a free port for your server |

## 20. Show a complete workflow

1. Sign in as Sahil, create an INR project company and select it.
2. Upload Maharashtra Sales Project.xlsx, select Cleaned_data, review the mapping, validate and confirm.
3. Open Sales Transactions and inspect one order with its product lines.
4. Open Executive Dashboard, then District and Villages. Select Pune and a village or town. Explain how the filters change the totals.
5. Generate an Excel report for that scope and compare the same status conditions with the source.
6. In DB Browser, inspect the corresponding sales_order_items row. Save a deliberate, documented correction and watch the dashboard update. Restore the source value if it was a temporary project change.
7. Sign in as Suyash and show analysis and report access for the assigned company. Sign in as Kshitij to show read-only dashboard access.
8. Finish by checking the import batch and audit log. Sign out from the profile menu.

## 21. Close and back up the project

Save all intended DB Browser edits and close its database tab. Stop the application server with Ctrl+C. With database connections closed, copy instance/commerceiq.db to a dated backup location. Include the source project and .env separately in a private backup when configuration recovery is needed. Passwords in the database are hashes. Keep configured secrets private.

For a fresh cloud database, follow README.md to configure Supabase, run migrations, initialize roles and create an administrator. The current verified local configuration uses SQLite.


## Revised permissions and current sample files

Permanent deletion is exclusive to Super Admin for transaction rows, users, companies, import history, products, categories and subcategories. Backend routes enforce the restriction even if another role submits a delete URL directly. Company Admin can still archive products. Direct database access through an external editor is governed by access to the file.

Use the current Upload Excel Files package with 16 products, 576 purchase lines, 3,104 sales lines, 127 returns and 16 inventory snapshots. Import the numbered files into the same company. Records is the source worksheet for four datasets, and Cleaned_data is the sales source. Expected Results.xlsx is a reconciliation workbook.

The application is E-CommereceIQ, and the configured local address is http://127.0.0.1:5001. Run .\.venv\Scripts\python run.py from the VS Code project terminal or use Ctrl+Shift+B to launch its configured task. The terminal must remain open while the server is running.

The geography fields are country = India, state = Maharashtra, region = District and city = Village / town. District examples are Satara, Pune and Kolhapur. Locality examples include both villages and towns.

Dashboard polls run about every five seconds when visible and not editing a filter. Saved transaction list changes can trigger a reload. A database write lock requires saving intended DB Browser edits and closing its active database tab before application writes can proceed.

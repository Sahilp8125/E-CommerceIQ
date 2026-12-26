# Verification

## Add and edit recovery

The live SQLite file was blocked by DB Browser processes retaining a write lock. After the user saved the intended edits, the remaining DB Browser processes were stopped and the live write check passed. Database lock errors now return HTTP 503 with instructions to save and close the conflicting connection.

The existing suite excluding the large-file exercise completed with 44 passed and one original-workbook test skipped. Seven additional checks passed for record creation, edit, removal, administration forms and locked-database recovery. Edge verified live sign-in and add/edit/archive for products, plus add/edit/delete for sales, purchases, returns and inventory. Temporary business records were removed after the browser check. Their audit entries remain as verification history.

## Automated testing

Run `.\.venv\Scripts\python -m pytest -q` from the workspace. Tests create isolated SQLite databases and use deterministic inputs for assertions. They cover sign-in, inactive accounts, rate limiting, CSRF, all roles, company isolation, company and user creation, XLSX and CSV validation, duplicate prevention, order lines, rollback, transaction CRUD, formulas, missing cost, zero-denominator handling, reporting and chart filters.

The full run completed with **44 passed and 1 skipped**. A separately executed regression test for the four distinct project accounts and password rotation also passed. The 51,271-row test took about 62 seconds, including workbook generation and database assertions.

The 51,271-row test writes a generated workbook using the 21 documented source columns. It imports only `Cleaned_data` and asserts 51,271 lines, 25,636 orders, 5,127,100 in sales and 205,090 in signed profit. KPI, Pivot tables and Dashboard are present in the test workbook and excluded by the importer.

The original-workbook test is conditional on `COMMERCEIQ_REFERENCE_XLSX` or a workbook at `reference_documents/ECommerce_Data_Analysis.xlsx`. The original workbook was unavailable during local verification.

## Database and browser review

- SQLite was migrated and seeded with seven clearly labeled generated company workspaces. The Alembic model check reported no pending schema operations.
- PostgreSQL migration SQL compiled offline. A real Supabase connection and PostgreSQL runtime verification require a configured project.
- Edge was used to review the app at 1366 × 768 and 1920 × 1080. Page-width checks also ran at 1280 × 720, 1440 × 900, and 2560 × 1440. The browser checklist exercises the administrator and analyst logins, dashboard totals and charts, date and region filters, theme controls, company and user management, workbook mapping and confirmation, purchase, profit, product and geographic analytics, Excel/CSV/PDF downloads and cross-company restrictions. The review checked that the browser requested assets only from the local app.
- All four seeded role accounts signed in successfully with CSRF protection enabled.
- The browser review used port 5001 because an existing local site used port 5000.

## Latest verification

The complete project run finished with **59 passed and 1 skipped** in 578.91 seconds. The skipped case requires the original source workbook. The generated 51,271-row workbook exercise is included in that run. A subsequent wording revision passed four focused checks for page labels, account setup, role permissions and company isolation. The earlier counts above describe historical checks.

The final application uses INR and Maharashtra districts and villages. Company-assigned roles can access their authorized AJIO records. Only Super Admin can permanently delete records. Local database files and account credentials are excluded from version control.

## Current screenshots

The following screens were captured at 1440 by 940 pixels from the current local project.

| View | Screenshot |
| --- | --- |
| Login | [Open screenshot](screenshots/current/login.png) |
| Executive dashboard | [Open screenshot](screenshots/current/executive.png) |
| Sales analytics | [Open screenshot](screenshots/current/sales.png) |
| Purchase analytics | [Open screenshot](screenshots/current/purchases.png) |
| Profit and loss | [Open screenshot](screenshots/current/profit.png) |
| Product analytics | [Open screenshot](screenshots/current/products.png) |
| District and village analytics | [Open screenshot](screenshots/current/regions.png) |
| Inventory | [Open screenshot](screenshots/current/records-inventory.png) |
| Excel upload | [Open screenshot](screenshots/current/data-import.png) |
| Import history | [Open screenshot](screenshots/current/data-imports.png) |
| Reports | [Open screenshot](screenshots/current/reports.png) |
| Roles and permissions | [Open screenshot](screenshots/current/admin-roles.png) |
| Category selection | [Open screenshot](screenshots/current/category-filter.png) |

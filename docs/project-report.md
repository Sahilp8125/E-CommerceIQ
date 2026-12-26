# E-Commerce Business Intelligence and Sales Analytics System

## Abstract

E-CommereceIQ provides a multi-company workspace for turning spreadsheet extracts into validated sales, purchasing, return and inventory data. A Flask application controls access to each company’s records, aggregates performance in SQL, and delivers interactive dashboards and downloadable reports. Missing costs and operational fields remain identifiable in the results. The project shows a complete data path from upload and validation to analysis and reporting.

## Introduction and problem statement

Online retailers collect order, product, customer and delivery data across many exports. Analysts spend time aligning headers, cleaning values and rebuilding comparable summaries. Duplicate order lines can inflate sales, and incomplete cost records can produce misleading profit estimates. Reporting across companies creates an additional requirement to isolate source data, access and monetary units.

The project’s objective is to provide a repeatable workflow for mapping source columns, validating rows, recording import actions, and answering questions about sales, order patterns, products, profitability and operating activity.

## Literature review

The six-page *E-Commerce Data Analysis · Detailed Literature Review* describes manual sales reporting, spreadsheets, Python analytics and interactive BI tools. It identifies a progression from manual totals to repeatable data preparation, trend and KPI computation, and visual reporting. It calls out duplicate and incomplete input, maintenance effort, skills and customer privacy as practical limitations. It presents payment, order status, geographic and product dimensions as candidates for analysis when source records provide them. See the [local literature review](../reference_documents/E-Commerce_Data_Analysis_Literature_Review.pdf).

The existing approach in the project brief uses Excel’s cleaned transaction sheet, KPI formulas, pivot tables and dashboard. The final insight report and original workbook were unavailable for source review. The workbook layout and header names discussed in this report come from the project brief. The literature review illustrates average order value with a delivered-order denominator. E-CommereceIQ uses distinct recognized orders to match its recognized-sales numerator and documents the rule in the KPI tooltips.

The proposed system adds multi-company access controls, database migrations, tracked dataset imports, role-specific activity, SQL aggregation and report export. Purchase expenditure and inventory are additional input datasets. Their values cannot be inferred from the sales sheet alone.

## Objectives and scope

- Accept original-format sales workbooks and configurable XLSX or CSV templates for five datasets.
- Detect invalid values and duplicate transaction lines before insertion.
- Protect company records through authenticated, tenant-scoped application routes.
- Compute explainable sales, order and financial KPIs on filtered data.
- Support comparisons with monetary rankings separated by currency.
- Export company-scoped reports and support repeatable local project workflows.

The project covers historical business analytics and administration. Online storefront and payment processing are outside the project scope.

## Requirements

| Type | Criteria |
| --- | --- |
| Functional | Company and user lifecycle, role enforcement, staged import, mapping, data-quality counts, record management, filtered charts, comparison, reports and audit history |
| Accuracy | Distinct order counts, line-level storage, explicit missing-value behavior, stable line keys and transaction rollback |
| Performance | Server-side transaction pagination, indexed relationships, SQL aggregates, bulk line insertion and 50,000-row ingestion |
| Usability | Desktop layout, theme switch, persistent navigation preference, worksheet preview, keyboard-accessible filters, named empty states and readable reports |
| Portability | Windows batch scripts, SQLite local mode and environment-configured PostgreSQL |
| Hardware | A Windows 10 or 11 desktop or laptop with a modern browser, at least 4 GB RAM, and space for Python dependencies, uploaded files, SQLite and exports |
| Software | Python 3.12 or later, listed Python packages, and Edge or Chrome. A Supabase project is needed only for cloud SQL deployment. |

## Architecture and implementation

Flask Blueprints handle identity, dashboard, uploads, record management, reports and administration. A common authorization layer checks roles and resolves each company scope. Jinja renders the workspace, and Fetch updates the analytics without a full page refresh. Record pages paginate through the database.

OpenPyXL reads Excel worksheets in streaming mode. CSV uses a delimiter-aware reader and Pandas builds the tabular input. The cleaning service converts dates and numeric types, normalizes names and statuses, keeps unavailable financial values as NULL and generates row-level corrections. Validation precedes the import transaction. The transaction serializes mutations per company, writes normalized order/catalog references, adds line rows in blocks and stores batch metrics and errors. The SQL service computes aggregate coverage, distinct order counts and dimensions before sending chart data to the browser.

See [architecture and data flows](architecture.md), [table descriptions and KPI formulas](database-and-kpis.md), [example SQL queries](../database/analytics_queries.sql) and [actual verification](verification.md).

## Advantages, limitations and future scope

Repeatable import validation reduces manual spreadsheet work. Company-scoped queries and an audit log support oversight. Local mode makes the application usable without an active cloud session. Exported KPI definitions make the calculations easier to review during a viva.

Data quality and coverage depend on the uploaded files. Sales without status use reported amounts. Partial expenses prevent a complete calculated profit, and purchase expenditure does not establish COGS. Without a stable line ID, changes to an existing source row cannot reliably be distinguished from a new line. Source catalogs with duplicate names should use stable product codes. The local deployment uses generated company data. Supabase connectivity and original-workbook testing depend on those resources becoming available.

Potential extensions include scheduled imports, inventory valuation by lot, reconciliation between refund and net-sales systems, fiscal calendars per company, and forecasting using historical data. The current insights are deterministic observations and suggested actions derived from filtered records.

## Conclusion

E-CommereceIQ connects input validation, relational storage and business reporting in one student-maintainable application. Its treatment of tenant access and data coverage shows how reporting rules and security shape the reliability of the dashboard.

## Viva questions and answers

1. **Why use distinct order IDs?** Orders often contain multiple product lines. Distinct counts prevent those lines from inflating order volume.
2. **How does a repeated upload get detected?** A SHA-256 content fingerprint and worksheet identify repeated uploads within each company and dataset. Stable order and line IDs identify existing line records across files.
3. **Why is purchase spending different from COGS?** Purchase spending includes inventory acquired during the period. COGS assigns cost to the units that were actually sold.
4. **What happens when a source omits profit?** The system calculates profit only when sales, COGS and the tracked expenses are present. Otherwise the value stays unavailable.
5. **Where does company isolation happen?** Backend permission checks restrict company selection. Queries filter on the company and tenant-constrained joins keep associated records in the same company.
6. **What happens when an import fails halfway?** Batch creation, writes and replacement deletes share a database transaction. A failure rolls the operation back.
7. **How is the app able to run offline?** SQLite runs in the local Python process and the chart, style and font assets are included in the project.
8. **How are profit and loss represented?** Signed profits are summed. Positive profits and the absolute sum of negative profits are additionally reported as separate values.
9. **Why use a SQL database for dashboards?** Grouping, filtering and distinct counts can run near indexed data so the application transfers only the resulting summaries.
10. **Why are currencies separated in comparison?** Currency amounts are only comparable after a currency conversion or within a common currency. This project ranks monetary figures within each currency.

## References

- *E-Commerce Data Analysis · Detailed Literature Review*, local project reference, six pages. [PDF](../reference_documents/E-Commerce_Data_Analysis_Literature_Review.pdf)
- *Master Project Development Prompt*, supplied project brief and documented workbook layout.
- Supabase database connection guide. [Supabase documentation](https://supabase.com/docs/guides/database/connecting-to-postgres)

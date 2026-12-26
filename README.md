# E-CommereceIQ · Smart Business Analytics

E-CommereceIQ is a multi-company Flask application for importing business data and analyzing sales, purchases, profitability, products, customers, operations and inventory. Project company names identify generated workspaces. Their figures are generated for the project and are unrelated to the companies’ official records.

## Run on Windows

For a first-time GitHub checkout, run these commands in the VS Code terminal:

```powershell
git clone https://github.com/Sahilp8125/E-CommerceIQ.git
cd E-CommerceIQ
Copy-Item .env.example .env
.\setup.bat
.\.venv\Scripts\python -m flask --app run create-admin
.\start.bat
```

The administrator command creates your own Super Admin account. After signing in, create a company, assign users to it, and upload the numbered workbooks in **Upload Excel Files** to that company. The live local database, account passwords and private environment settings are excluded from GitHub.

For an existing local installation, use the following commands.

From PowerShell in this folder, run:

```powershell
.\setup.bat
.\start.bat
```

Open [E-CommereceIQ](http://127.0.0.1:5001). Keep the VS Code terminal open while the server runs. Use the assigned project account and select AJIO to view the current uploaded records. The database stores password hashes.

For an optional new generated project dataset, run `python -m flask --app run seed-project`. Add `--accounts` only when creating the four role-based project accounts. This setup command is unnecessary for the existing database.

If another application uses port 5001, set `$env:PORT = '5002'` before starting the application, then open that port. Set `COMMERCEIQ_BROWSER_URL` to the same URL before running the browser review.

For a fresh deployment, run `python -m flask --app run create-admin` and follow the hidden password prompt. If using PowerShell without activating the virtual environment, replace `python` with `.\.venv\Scripts\python`.

### Manual setup

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m flask --app run db upgrade
.\.venv\Scripts\python -m flask --app run init-roles
.\.venv\Scripts\python run.py
```

With `DATABASE_URL` unset, E-CommereceIQ uses local SQLite. After installation, the local project can run offline. Bootstrap, icons, Inter, jQuery, DataTables, Plotly and Chart.js are bundled with the application.

## Supabase PostgreSQL

1. Create a Supabase project and open **Connect** in the project dashboard.
2. Copy the database connection URI. Use the **direct connection** when your network supports it or the **session pooler** for an IPv4-only Windows connection.
3. Copy `.env.example` to `.env`. Set `DATABASE_URL` to the database URI and `SECRET_KEY` to a private random value. Generate a key with `python -c "import secrets; print(secrets.token_hex(32))"`. Keep the URI's database password URL-encoded.
4. Run `python -m flask --app run db upgrade` and `python -m flask --app run db current` using the environment for that database.
5. Run `python -m flask --app run init-roles` and `python -m flask --app run create-admin`.
6. Run `python -m flask --app run seed-project` if you want labeled generated companies in this database, or create a company and import its files in the web UI.
7. Start the app with `python run.py`. Run the web server behind HTTPS and set `COOKIE_SECURE=1` when deploying it beyond loopback.

The application uses psycopg and requires TLS for PostgreSQL. Use `sslmode=verify-full` and the Supabase CA certificate in `sslrootcert` for hostname and certificate verification. Alembic is the supported initialization path. Use [Connecting to Postgres](https://supabase.com/docs/guides/database/connecting-to-postgres) for the current connection choices and certificate instructions.

The local verification uses SQLite. Supabase migrations and runtime connectivity require a configured project.

## Import and analyze data

1. Create or select a company. Open **Data Management → Upload Data**.
2. Choose sales, products, purchases, returns or inventory. Each type has its own downloadable Excel template.
3. Upload a CSV or XLSX file, choose the worksheet, and check the first 20 rows and column mapping. Validation shows invalid rows, duplicate candidates and completeness.
4. Select an import mode and confirm. For corrections to existing sales or purchase lines, provide stable line IDs in both versions of the file. Replace requires explicit confirmation and a validation result with zero invalid rows.
5. Open an analytics dashboard, adjust the date and dimension filters, and generate a report. Transactions support server-side search, sorting and pagination.

For the original workbook, add it to `reference_documents` and create a dedicated company with its own code and reporting currency. Select **Cleaned_data**. A command-line equivalent is:

```powershell
.\.venv\Scripts\python -m flask --app run import-file REFERENCE sales ".\reference_documents\ECommerce_Data_Analysis.xlsx" --sheet Cleaned_data
```

The original workbook and final business insight report were unavailable here. The importer recognizes the documented headers, and the tests include a generated workbook with the same 21-column layout.

## Modules and stack

| Area | Implementation |
| --- | --- |
| Identity and administration | Four built-in roles, company assignments, Flask-Login sessions, scrypt password hashes, CSRF protection, sign-in throttling, account status, company and user management, audit log and notifications |
| Data management | XLSX and CSV staging, mapping and validation, batch import, sales and purchase records, product catalog, returns and inventory |
| Analytics | Executive, sales, purchases, profit and loss, products, customers, geography, orders, shipping and payment, filtered insights and Super Admin company comparison |
| Reports | CSV, Excel, PDF, print and filtered record exports |
| Platform | Python, Flask Blueprints, SQLAlchemy, Alembic, Supabase PostgreSQL or SQLite, Pandas, NumPy, OpenPyXL, ReportLab, Waitress, Jinja, Bootstrap, jQuery, DataTables, Plotly.js and Chart.js |

## Tests and documentation

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python tests/browser_review.py
```

Run the browser review while the seeded application is running. It uses installed Microsoft Edge. For the optional original-workbook pytest, set `COMMERCEIQ_REFERENCE_XLSX` or put the workbook in `reference_documents`.

- [Academic project report](docs/project-report.md)
- [Architecture, data flows and ER diagram](docs/architecture.md)
- [Database and KPI methodology](docs/database-and-kpis.md)
- [Verification and screenshots](docs/verification.md)
- [PostgreSQL schema](database/schema.sql), [seed statements](database/seed.sql) and [analytics SQL examples](database/analytics_queries.sql)
- [Reference document inventory](reference_documents/README.md)

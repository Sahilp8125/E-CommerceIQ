# System architecture

```mermaid
flowchart LR
    Browser["Windows browser<br/>Bootstrap · jQuery · Plotly"]
    App["Waitress + Flask<br/>Jinja pages and JSON APIs"]
    Auth["Flask-Login<br/>Role and company checks"]
    Import["Import service<br/>OpenPyXL · Pandas · NumPy"]
    Analytics["SQL analytics and reports"]
    Stage[("Local upload staging")]
    SQL[("Supabase PostgreSQL<br/>or local SQLite")]
    Browser -->|HTTPS in deployment| App
    App --> Auth
    Auth --> SQL
    App --> Import
    Import --> Stage
    Import --> SQL
    App --> Analytics
    Analytics --> SQL
    Analytics -->|CSV · Excel · PDF| Browser
```

## Use cases

```mermaid
flowchart LR
    Super["Super Admin"] --> Manage["Manage companies and access"]
    Super --> Compare["Compare companies and review audits"]
    Company["Company Admin"] --> ManageUsers["Manage assigned analysts and viewers"]
    Super --> Load["Import files and maintain records"]
    Company --> Load
    Analyst["Company Analyst"] --> Inspect["Explore transactions and export reports"]
    Company --> Inspect
    Super --> Inspect
    Viewer["Company Viewer"] --> Read["View executive, sales, product and insight dashboards"]
    Analyst --> Read
    Company --> Read
    Super --> Read
```

## Data flow level 0

```mermaid
flowchart LR
    Admin["Administrator"] -->|Uploads and access settings| Service(("E-CommereceIQ"))
    User["Company user"] -->|Credentials and filters| Service
    Service -->|Validation, charts and reports| Admin
    Service -->|Authorized analytics and reports| User
    Service <--> |Scoped business and audit records| Database[("SQL database")]
```

## Data flow level 1

```mermaid
flowchart TD
    Raw["Source workbook or CSV"] --> Stage["1. Stage file and detect worksheets"]
    Stage --> Map["2. Review source preview and map columns"]
    Map --> Clean["3. Validate types, required fields and duplicates"]
    Clean --> Review["4. Review counts and corrections"]
    Review --> Commit["5. Confirm and persist valid rows in one transaction"]
    Commit --> Rows[("Sales, purchases, catalog, returns and inventory")]
    Commit --> Batch[("Import batches and validation errors")]
    Filters["Authorized company and reporting filters"] --> Compute["6. Aggregate available data in SQL"]
    Rows --> Compute
    Compute --> Dash["Interactive dashboard"]
    Compute --> Report["Report and export"]
```

## Entity relationships

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    USERS ||--o{ USER_COMPANY_ACCESS : receives
    COMPANIES ||--o{ USER_COMPANY_ACCESS : grants
    COMPANIES ||--o{ CATEGORIES : owns
    COMPANIES ||--o{ CUSTOMERS : owns
    COMPANIES ||--o{ PRODUCTS : catalogs
    COMPANIES ||--o{ SALES_ORDERS : records
    COMPANIES ||--o{ PURCHASE_ORDERS : records
    COMPANIES ||--o{ IMPORT_BATCHES : receives
    CATEGORIES ||--o{ SUBCATEGORIES : contains
    CATEGORIES o|--o{ PRODUCTS : classifies
    SUBCATEGORIES o|--o{ PRODUCTS : classifies
    CUSTOMERS o|--o{ SALES_ORDERS : places
    SALES_ORDERS ||--o{ SALES_ORDER_ITEMS : contains
    PURCHASE_ORDERS ||--o{ PURCHASE_ORDER_ITEMS : contains
    PRODUCTS ||--o{ SALES_ORDER_ITEMS : sold
    PRODUCTS ||--o{ PURCHASE_ORDER_ITEMS : purchased
    PRODUCTS ||--o{ RETURNS : returned
    PRODUCTS ||--o{ INVENTORY : counted
    IMPORT_BATCHES ||--o{ IMPORT_ERRORS : records
    IMPORT_BATCHES o|--o{ SALES_ORDER_ITEMS : traces
    IMPORT_BATCHES o|--o{ PURCHASE_ORDER_ITEMS : traces
    IMPORT_BATCHES o|--o{ RETURNS : traces
    USERS o|--o{ AUDIT_LOGS : performs
    COMPANIES o|--o{ AUDIT_LOGS : scopes
```

Returns carry a company-scoped source order code. They can arrive before the sales dataset is loaded. Application settings and login throttles are support tables without transactional relationships.

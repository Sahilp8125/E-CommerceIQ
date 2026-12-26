"""Enable RLS on CommerceIQ tables exposed through the PostgreSQL public schema."""

from alembic import op

revision = "a41a7b89528d"
down_revision = "06375d35053d"
branch_labels = None
depends_on = None

TABLES = (
    "companies", "roles", "users", "user_company_access", "categories", "subcategories",
    "products", "customers", "sales_orders", "sales_order_items", "purchase_orders",
    "purchase_order_items", "returns", "inventory", "import_batches", "import_errors",
    "audit_logs", "application_settings", "login_attempts",
)


def upgrade():
    if op.get_context().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        tables = ", ".join(TABLES)
        op.execute(f"REVOKE ALL PRIVILEGES ON TABLE {tables} FROM PUBLIC")
        for role in ("anon", "authenticated"):
            op.execute(f"""
                DO $commerceiq$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                        EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE {tables} FROM {role}';
                    END IF;
                END;
                $commerceiq$
            """)


def downgrade():
    if op.get_context().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

-- PostgreSQL schema reference. Use Alembic migrations to initialize deployments.
BEGIN;

CREATE TABLE application_settings (
	key VARCHAR(80) NOT NULL, 
	value VARCHAR(500) NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (key)
);

CREATE TABLE companies (
	name VARCHAR(160) NOT NULL, 
	code VARCHAR(30) NOT NULL, 
	logo VARCHAR(500), 
	industry VARCHAR(100), 
	company_type VARCHAR(80), 
	email VARCHAR(254), 
	phone VARCHAR(40), 
	address VARCHAR(500), 
	website VARCHAR(500), 
	currency VARCHAR(3) NOT NULL, 
	active BOOLEAN NOT NULL, 
	sample BOOLEAN NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);

CREATE TABLE login_attempts (
	key VARCHAR(250) NOT NULL, 
	count INTEGER NOT NULL, 
	expires INTEGER NOT NULL, 
	PRIMARY KEY (key)
);

CREATE TABLE roles (
	code VARCHAR(32) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE categories (
	name VARCHAR(160) NOT NULL, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, name), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE customers (
	code VARCHAR(120) NOT NULL, 
	name VARCHAR(250), 
	segment VARCHAR(100), 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, code), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE import_batches (
	kind VARCHAR(25) NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	file_hash VARCHAR(64) NOT NULL, 
	content_key VARCHAR(64) NOT NULL, 
	worksheet VARCHAR(100), 
	mode VARCHAR(20) NOT NULL, 
	metrics JSON NOT NULL, 
	sample BOOLEAN NOT NULL, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, kind, content_key), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE users (
	email VARCHAR(254) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	username VARCHAR(80), 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	active BOOLEAN NOT NULL, 
	last_login TIMESTAMP WITH TIME ZONE, 
	session_version INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	UNIQUE (username), 
	FOREIGN KEY(role) REFERENCES roles (code)
);

CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	company_id INTEGER, 
	action VARCHAR(70) NOT NULL, 
	module VARCHAR(50) NOT NULL, 
	record_id VARCHAR(120), 
	result VARCHAR(30) NOT NULL, 
	timestamp TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE import_errors (
	id SERIAL NOT NULL, 
	batch_id INTEGER NOT NULL, 
	row_number INTEGER NOT NULL, 
	field VARCHAR(120) NOT NULL, 
	original TEXT, 
	message VARCHAR(250) NOT NULL, 
	correction VARCHAR(250) NOT NULL, 
	company_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE purchase_orders (
	purchase_code VARCHAR(120) NOT NULL, 
	purchase_date DATE NOT NULL, 
	supplier VARCHAR(160), 
	payment_status VARCHAR(60), 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, purchase_code), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE sales_orders (
	order_code VARCHAR(120) NOT NULL, 
	order_date DATE NOT NULL, 
	ship_date DATE, 
	ship_mode VARCHAR(80), 
	customer_id INTEGER, 
	country VARCHAR(100), 
	state VARCHAR(100), 
	city VARCHAR(100), 
	region VARCHAR(100), 
	market VARCHAR(100), 
	priority VARCHAR(80), 
	status VARCHAR(50), 
	payment VARCHAR(80), 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, order_code), 
	FOREIGN KEY(customer_id) REFERENCES customers (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE subcategories (
	category_id INTEGER NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, category_id, name), 
	FOREIGN KEY(category_id) REFERENCES categories (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE user_company_access (
	user_id INTEGER NOT NULL, 
	company_id INTEGER NOT NULL, 
	PRIMARY KEY (user_id, company_id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE products (
	code VARCHAR(120) NOT NULL, 
	name VARCHAR(250) NOT NULL, 
	category_id INTEGER, 
	subcategory_id INTEGER, 
	active BOOLEAN NOT NULL, 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, code), 
	FOREIGN KEY(category_id) REFERENCES categories (id), 
	FOREIGN KEY(subcategory_id) REFERENCES subcategories (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE inventory (
	product_id INTEGER NOT NULL, 
	snapshot_date DATE NOT NULL, 
	opening INTEGER, 
	purchased INTEGER, 
	sold INTEGER, 
	returned INTEGER, 
	adjustment INTEGER, 
	reorder_level INTEGER, 
	unit_cost NUMERIC(18, 4), 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, product_id, snapshot_date), 
	FOREIGN KEY(product_id) REFERENCES products (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE purchase_order_items (
	order_id INTEGER NOT NULL, 
	product_id INTEGER NOT NULL, 
	line_key VARCHAR(110) NOT NULL, 
	line_code VARCHAR(120), 
	quantity INTEGER NOT NULL, 
	unit_cost NUMERIC(18, 4), 
	amount NUMERIC(18, 4) NOT NULL, 
	charges NUMERIC(18, 4), 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, line_key), 
	FOREIGN KEY(order_id) REFERENCES purchase_orders (id), 
	FOREIGN KEY(product_id) REFERENCES products (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE returns (
	return_code VARCHAR(120) NOT NULL, 
	order_code VARCHAR(120) NOT NULL, 
	product_id INTEGER NOT NULL, 
	return_date DATE NOT NULL, 
	quantity INTEGER NOT NULL, 
	refund NUMERIC(18, 4), 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, return_code), 
	FOREIGN KEY(product_id) REFERENCES products (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE TABLE sales_order_items (
	order_id INTEGER NOT NULL, 
	product_id INTEGER NOT NULL, 
	line_key VARCHAR(110) NOT NULL, 
	line_code VARCHAR(120), 
	quantity INTEGER NOT NULL, 
	sales NUMERIC(18, 4) NOT NULL, 
	discount NUMERIC(9, 6), 
	unit_price NUMERIC(18, 4), 
	unit_cost NUMERIC(18, 4), 
	cogs NUMERIC(18, 4), 
	shipping_cost NUMERIC(18, 4), 
	other_expenses NUMERIC(18, 4), 
	profit NUMERIC(18, 4), 
	rating NUMERIC(4, 2), 
	source_year INTEGER, 
	batch_id INTEGER, 
	company_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	modified_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	created_by INTEGER, 
	modified_by INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (company_id, line_key), 
	FOREIGN KEY(order_id) REFERENCES sales_orders (id), 
	FOREIGN KEY(product_id) REFERENCES products (id), 
	FOREIGN KEY(batch_id) REFERENCES import_batches (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
);

CREATE INDEX ix_categories_company_id ON categories (company_id);

CREATE INDEX ix_customers_company_id ON customers (company_id);

CREATE INDEX ix_import_batches_company_id ON import_batches (company_id);

CREATE INDEX ix_audit_logs_company_id ON audit_logs (company_id);

CREATE INDEX ix_audit_logs_timestamp ON audit_logs (timestamp);

CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);

CREATE INDEX ix_import_errors_batch_id ON import_errors (batch_id);

CREATE INDEX ix_import_errors_company_id ON import_errors (company_id);

CREATE INDEX ix_purchase_orders_batch_id ON purchase_orders (batch_id);

CREATE INDEX ix_purchase_orders_company_id ON purchase_orders (company_id);

CREATE INDEX ix_purchase_orders_purchase_code ON purchase_orders (purchase_code);

CREATE INDEX ix_purchase_orders_purchase_date ON purchase_orders (purchase_date);

CREATE INDEX ix_sales_company_date ON sales_orders (company_id, order_date);

CREATE INDEX ix_sales_orders_batch_id ON sales_orders (batch_id);

CREATE INDEX ix_sales_orders_company_id ON sales_orders (company_id);

CREATE INDEX ix_sales_orders_customer_id ON sales_orders (customer_id);

CREATE INDEX ix_sales_orders_order_code ON sales_orders (order_code);

CREATE INDEX ix_sales_orders_order_date ON sales_orders (order_date);

CREATE INDEX ix_subcategories_category_id ON subcategories (category_id);

CREATE INDEX ix_subcategories_company_id ON subcategories (company_id);

CREATE INDEX ix_user_company_access_company_id ON user_company_access (company_id);

CREATE INDEX ix_products_batch_id ON products (batch_id);

CREATE INDEX ix_products_category_id ON products (category_id);

CREATE INDEX ix_products_company_id ON products (company_id);

CREATE INDEX ix_products_subcategory_id ON products (subcategory_id);

CREATE INDEX ix_inventory_batch_id ON inventory (batch_id);

CREATE INDEX ix_inventory_company_id ON inventory (company_id);

CREATE INDEX ix_inventory_product_id ON inventory (product_id);

CREATE INDEX ix_inventory_snapshot_date ON inventory (snapshot_date);

CREATE INDEX ix_purchase_order_items_batch_id ON purchase_order_items (batch_id);

CREATE INDEX ix_purchase_order_items_company_id ON purchase_order_items (company_id);

CREATE INDEX ix_purchase_order_items_order_id ON purchase_order_items (order_id);

CREATE INDEX ix_purchase_order_items_product_id ON purchase_order_items (product_id);

CREATE INDEX ix_returns_batch_id ON returns (batch_id);

CREATE INDEX ix_returns_company_id ON returns (company_id);

CREATE INDEX ix_returns_order_code ON returns (order_code);

CREATE INDEX ix_returns_product_id ON returns (product_id);

CREATE INDEX ix_returns_return_date ON returns (return_date);

CREATE INDEX ix_sales_order_items_batch_id ON sales_order_items (batch_id);

CREATE INDEX ix_sales_order_items_company_id ON sales_order_items (company_id);

CREATE INDEX ix_sales_order_items_order_id ON sales_order_items (order_id);

CREATE INDEX ix_sales_order_items_product_id ON sales_order_items (product_id);


ALTER TABLE companies ENABLE ROW LEVEL SECURITY;
ALTER TABLE roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_company_access ENABLE ROW LEVEL SECURITY;
ALTER TABLE categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE subcategories ENABLE ROW LEVEL SECURITY;
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales_order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE returns ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE import_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE import_errors ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE application_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE login_attempts ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE companies, roles, users, user_company_access, categories, subcategories, products, customers, sales_orders, sales_order_items, purchase_orders, purchase_order_items, returns, inventory, import_batches, import_errors, audit_logs, application_settings, login_attempts FROM PUBLIC;
DO $commerceiq$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                        EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE companies, roles, users, user_company_access, categories, subcategories, products, customers, sales_orders, sales_order_items, purchase_orders, purchase_order_items, returns, inventory, import_batches, import_errors, audit_logs, application_settings, login_attempts FROM anon';
                    END IF;
                END;
                $commerceiq$;
DO $commerceiq$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                        EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE companies, roles, users, user_company_access, categories, subcategories, products, customers, sales_orders, sales_order_items, purchase_orders, purchase_order_items, returns, inventory, import_batches, import_errors, audit_logs, application_settings, login_attempts FROM authenticated';
                    END IF;
                END;
                $commerceiq$;

COMMIT;

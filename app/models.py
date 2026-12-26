from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import UniqueConstraint, Index
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utcnow():
    return datetime.now(timezone.utc)


def text(size=120, **options):
    return db.Column(db.String(size), **options)


def foreign(table, **options):
    return db.Column(db.ForeignKey(table + ".id"), **options)


MONEY = db.Numeric(18, 4)


class Record:
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    modified_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow,
                            nullable=False)
    created_by = db.Column(db.Integer)
    modified_by = db.Column(db.Integer)


class Tenant:
    company_id = foreign("companies", nullable=False, index=True)


class Imported(Tenant, Record):
    batch_id = foreign("import_batches", index=True)


class Company(Record, db.Model):
    __tablename__ = "companies"
    name = text(160, nullable=False)
    code = text(30, unique=True, nullable=False)
    logo = text(500)
    industry = text(100)
    company_type = text(80)
    email = text(254)
    phone = text(40)
    address = text(500)
    website = text(500)
    currency = text(3, nullable=False, default="INR")
    active = db.Column(db.Boolean, nullable=False, default=True)
    sample = db.Column(db.Boolean, nullable=False, default=False)


class Role(db.Model):
    __tablename__ = "roles"
    code = text(32, primary_key=True)
    name = text(80, nullable=False)


class User(Record, UserMixin, db.Model):
    __tablename__ = "users"
    email = text(254, unique=True, nullable=False)
    name = text(nullable=False)
    username = text(80, unique=True)
    password_hash = text(255, nullable=False)
    role = db.Column(db.ForeignKey("roles.code"), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    last_login = db.Column(db.DateTime(timezone=True))
    session_version = db.Column(db.Integer, nullable=False, default=1)

    @property
    def is_active(self):
        return self.active

    def get_id(self):
        return f"{self.id}:{self.session_version}"

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def verify(self, password):
        return check_password_hash(self.password_hash, password)


class Access(db.Model):
    __tablename__ = "user_company_access"
    user_id = foreign("users", primary_key=True)
    company_id = foreign("companies", primary_key=True, index=True)


class Category(Tenant, Record, db.Model):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("company_id", "name"),)
    name = text(160, nullable=False)


class Subcategory(Tenant, Record, db.Model):
    __tablename__ = "subcategories"
    __table_args__ = (UniqueConstraint("company_id", "category_id", "name"),)
    category_id = foreign("categories", nullable=False, index=True)
    name = text(160, nullable=False)


class Product(Imported, db.Model):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    code = text(nullable=False)
    name = text(250, nullable=False)
    category_id = foreign("categories", index=True)
    subcategory_id = foreign("subcategories", index=True)
    active = db.Column(db.Boolean, nullable=False, default=True)


class Customer(Tenant, Record, db.Model):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    code = text(nullable=False)
    name = text(250)
    segment = text(100)


class SalesOrder(Imported, db.Model):
    __tablename__ = "sales_orders"
    __table_args__ = (UniqueConstraint("company_id", "order_code"),
                      Index("ix_sales_company_date", "company_id", "order_date"))
    order_code = text(nullable=False, index=True)
    order_date = db.Column(db.Date, nullable=False, index=True)
    ship_date = db.Column(db.Date)
    ship_mode = text(80)
    customer_id = foreign("customers", index=True)
    country = text(100)
    state = text(100)
    city = text(100)
    region = text(100)
    market = text(100)
    priority = text(80)
    status = text(50)
    payment = text(80)


class Sale(Imported, db.Model):
    __tablename__ = "sales_order_items"
    __table_args__ = (UniqueConstraint("company_id", "line_key"),)
    order_id = foreign("sales_orders", nullable=False, index=True)
    product_id = foreign("products", nullable=False, index=True)
    line_key = text(110, nullable=False)
    line_code = text()
    quantity = db.Column(db.Integer, nullable=False)
    sales = db.Column(MONEY, nullable=False)
    discount = db.Column(db.Numeric(9, 6))
    unit_price = db.Column(MONEY)
    unit_cost = db.Column(MONEY)
    cogs = db.Column(MONEY)
    shipping_cost = db.Column(MONEY)
    other_expenses = db.Column(MONEY)
    profit = db.Column(MONEY)
    rating = db.Column(db.Numeric(4, 2))
    source_year = db.Column(db.Integer)


class PurchaseOrder(Imported, db.Model):
    __tablename__ = "purchase_orders"
    __table_args__ = (UniqueConstraint("company_id", "purchase_code"),)
    purchase_code = text(nullable=False, index=True)
    purchase_date = db.Column(db.Date, nullable=False, index=True)
    supplier = text(160)
    payment_status = text(60)


class Purchase(Imported, db.Model):
    __tablename__ = "purchase_order_items"
    __table_args__ = (UniqueConstraint("company_id", "line_key"),)
    order_id = foreign("purchase_orders", nullable=False, index=True)
    product_id = foreign("products", nullable=False, index=True)
    line_key = text(110, nullable=False)
    line_code = text()
    quantity = db.Column(db.Integer, nullable=False)
    unit_cost = db.Column(MONEY)
    amount = db.Column(MONEY, nullable=False)
    charges = db.Column(MONEY)


class Return(Imported, db.Model):
    __tablename__ = "returns"
    __table_args__ = (UniqueConstraint("company_id", "return_code"),)
    return_code = text(nullable=False)
    order_code = text(nullable=False, index=True)
    product_id = foreign("products", nullable=False, index=True)
    return_date = db.Column(db.Date, nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False)
    refund = db.Column(MONEY)


class Inventory(Imported, db.Model):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("company_id", "product_id", "snapshot_date"),)
    product_id = foreign("products", nullable=False, index=True)
    snapshot_date = db.Column(db.Date, nullable=False, index=True)
    opening = db.Column(db.Integer)
    purchased = db.Column(db.Integer)
    sold = db.Column(db.Integer)
    returned = db.Column(db.Integer)
    adjustment = db.Column(db.Integer)
    reorder_level = db.Column(db.Integer)
    unit_cost = db.Column(MONEY)


class Batch(Tenant, Record, db.Model):
    __tablename__ = "import_batches"
    __table_args__ = (UniqueConstraint("company_id", "kind", "content_key"),)
    kind = text(25, nullable=False)
    filename = text(255, nullable=False)
    file_hash = text(64, nullable=False)
    content_key = text(64, nullable=False)
    worksheet = text(100)
    mode = text(20, nullable=False)
    metrics = db.Column(db.JSON, nullable=False)
    sample = db.Column(db.Boolean, nullable=False, default=False)


class ImportErrorRow(Tenant, db.Model):
    __tablename__ = "import_errors"
    id = db.Column(db.Integer, primary_key=True)
    batch_id = foreign("import_batches", nullable=False, index=True)
    row_number = db.Column(db.Integer, nullable=False)
    field = text(nullable=False)
    original = db.Column(db.Text)
    message = text(250, nullable=False)
    correction = text(250, nullable=False)


class Audit(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = foreign("users", index=True)
    company_id = foreign("companies", index=True)
    action = text(70, nullable=False)
    module = text(50, nullable=False)
    record_id = text()
    result = text(30, nullable=False, default="Success")
    timestamp = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Setting(Record, db.Model):
    __tablename__ = "application_settings"
    key = text(80, unique=True, nullable=False)
    value = text(500, nullable=False)


class LoginAttempt(db.Model):
    __tablename__ = "login_attempts"
    key = text(250, primary_key=True)
    count = db.Column(db.Integer, nullable=False)
    expires = db.Column(db.Integer, nullable=False)

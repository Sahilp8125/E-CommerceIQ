from sqlalchemy import delete, insert, select, update

from ..extensions import db
from ..models import (Batch, Category, Company, Customer, ImportErrorRow, Inventory, Product,
                      Purchase, PurchaseOrder, Return, Sale, SalesOrder, Subcategory, utcnow)
from .cleaning import InputError, digest

MODELS = {"sales": Sale, "products": Product, "purchases": Purchase,
          "returns": Return, "inventory": Inventory}
MODES = {"append": "Append new records", "update": "Update or insert records",
         "skip": "Skip duplicate records", "replace": "Replace selected dataset"}
ORDER_FIELDS = "order_date ship_date ship_mode country state city region market priority status payment".split()
SALE_FIELDS = "quantity sales discount unit_price unit_cost cogs shipping_cost other_expenses profit rating".split()
PURCHASE_FIELDS = "quantity unit_cost amount charges".split()
INVENTORY_FIELDS = "snapshot_date opening purchased sold returned adjustment reorder_level unit_cost".split()


def values(row, fields):
    return {field: row[field] for field in fields if field in row}


def lookup(model, company_id, key):
    return {key(record): record for record in db.session.scalars(
        select(model).where(model.company_id == company_id))}


class Catalog:
    def __init__(self, cid, actor, batch_id):
        self.cid = cid
        self.actor = actor
        self.batch_id = batch_id
        self.products = lookup(Product, cid, lambda p: p.code)
        self.categories = lookup(Category, cid, lambda c: c.name)
        subcategories = lookup(Subcategory, cid, lambda s: (s.category_id, s.name))
        self.subcategories = {(s.category_id, s.name): s for s in subcategories.values()}
        self.customers = lookup(Customer, cid, lambda c: c.code)

    def add(self, model, **fields):
        obj = model(company_id=self.cid, created_by=self.actor, modified_by=self.actor, **fields)
        db.session.add(obj)
        return obj

    def product(self, row, edit=False):
        code = row["product_id"]
        product = self.products.get(code)
        if product and not edit:
            return product
        category = None
        subcategory = None
        if name := row.get("category"):
            category = self.categories.get(name)
            if not category:
                category = self.categories[name] = self.add(Category, name=name)
                db.session.flush()
        else:
            category = next((entry for entry in self.categories.values()
                             if product and entry.id == product.category_id), None)
        if category and (name := row.get("subcategory")):
            key = (category.id, name)
            subcategory = self.subcategories.get(key)
            if not subcategory:
                subcategory = self.subcategories[key] = self.add(
                    Subcategory, category_id=category.id, name=name)
                db.session.flush()
        if not product:
            product = self.products[code] = self.add(
                Product, code=code, name=row.get("product_name", code), batch_id=self.batch_id,
                category_id=category.id if category else None,
                subcategory_id=subcategory.id if subcategory else None)
        else:
            product.name = row.get("product_name", product.name)
            if category and category.id != product.category_id:
                product.category_id = category.id
                product.subcategory_id = None
            if subcategory:
                product.subcategory_id = subcategory.id
            product.active = True
            product.modified_by = self.actor
            product.batch_id = self.batch_id or product.batch_id
        return product

    def customer(self, row):
        code = row.get("customer_id")
        if not code and row.get("customer_name"):
            code = "name:" + digest(row["customer_name"].casefold())
        if not code:
            return None
        customer = self.customers.get(code)
        if not customer:
            customer = self.customers[code] = self.add(
                Customer, code=code, name=row.get("customer_name"), segment=row.get("segment"))
        return customer


def existing_keys(kind, cid):
    if kind in {"sales", "purchases"}:
        model = MODELS[kind]
        return dict(db.session.execute(select(model.line_key, model.id)
                    .where(model.company_id == cid)).all())
    if kind == "products":
        return dict(db.session.execute(select(Product.code, Product.id)
                    .where(Product.company_id == cid, Product.active)).all())
    if kind == "returns":
        return dict(db.session.execute(select(Return.return_code, Return.id)
                    .where(Return.company_id == cid)).all())
    return {(code, date): ident for code, date, ident in db.session.execute(
        select(Product.code, Inventory.snapshot_date, Inventory.id).join(
            Product, (Product.id == Inventory.product_id) & (Product.company_id == cid))
        .where(Inventory.company_id == cid))}


def lock_company(cid, actor):
    # An SQL write serializes import and editing operations on SQLite, and takes a row lock on PostgreSQL.
    result = db.session.execute(update(Company).where(Company.id == cid, Company.active)
                                .values(modified_at=Company.modified_at))
    if result.rowcount != 1:
        raise InputError("The company is inactive or unavailable.")


def import_rows(company_id, kind, rows, errors, metrics, *, filename, file_hash, worksheet=None,
                mode="skip", actor=None, sample=False, confirmed=False, mapping=None):
    if mode not in MODES:
        raise InputError("Choose a valid import mode.")
    if mode == "replace" and (not confirmed or not rows or errors):
        raise InputError("Replace requires confirmation, valid records and no validation errors.")
    lock_company(company_id, actor)
    content_key = digest([file_hash, worksheet])
    prior = db.session.scalar(select(Batch.id).where(
        Batch.company_id == company_id, Batch.kind == kind, Batch.content_key == content_key))
    if prior:
        raise InputError(f"This file and worksheet were already imported in batch #{prior}.")
    existing = existing_keys(kind, company_id)
    duplicate_count = sum(key in existing for key, row in rows)
    if mode == "append" and duplicate_count:
        raise InputError("Append requires new line identifiers. Use Skip duplicates or Update.")
    metrics = dict(metrics, existing=duplicate_count, imported=0, updated=0, skipped=0)
    batch = Batch(company_id=company_id, kind=kind, filename=filename, file_hash=file_hash,
                  content_key=content_key, worksheet=worksheet, mode=mode, sample=sample,
                  created_by=actor, modified_by=actor, metrics=dict(metrics))
    db.session.add(batch)
    db.session.flush()
    if mode == "replace":
        if kind == "products":
            db.session.execute(update(Product).where(Product.company_id == company_id)
                               .values(active=False, modified_by=actor))
        else:
            db.session.execute(delete(MODELS[kind]).where(MODELS[kind].company_id == company_id))
            if kind in {"sales", "purchases"}:
                order_model = SalesOrder if kind == "sales" else PurchaseOrder
                db.session.execute(delete(order_model).where(order_model.company_id == company_id))
        existing = {}
    catalog = Catalog(company_id, actor, batch.id)
    orders = {}
    if kind == "sales":
        orders = lookup(SalesOrder, company_id, lambda order: order.order_code)
    if kind == "purchases":
        orders = lookup(PurchaseOrder, company_id, lambda order: order.purchase_code)
    pending, new_rows, changed_rows = [], [], []
    for key, row in rows:
        ident = existing.get(key)
        if ident and mode == "skip":
            metrics["skipped"] += 1
            continue
        product = catalog.product(row, edit=kind == "products" or
                                  product_needs_details(catalog, row))
        if kind == "products":
            metrics["updated" if ident else "imported"] += 1
            continue
        order = None
        if kind == "sales":
            code = row["order_id"]
            order = orders.get(code)
            header = values(row, ORDER_FIELDS)
            customer = catalog.customer(row)
            if not order:
                order = orders[code] = catalog.add(SalesOrder, order_code=code, batch_id=batch.id, **header)
            if customer and (not order.customer_id or mode == "update"):
                order.customer_id = customer.id
            if mode == "update":
                for field, value in header.items():
                    setattr(order, field, value)
                order.modified_by = actor
            if customer and customer.id is None:
                pending.append((order, customer))
            payload = dict(values(row, SALE_FIELDS), line_key=key, line_code=row.get("line_id"))
            if "year" in row:
                payload["source_year"] = row["year"]
        elif kind == "purchases":
            code = row["purchase_id"]
            order = orders.get(code)
            header = values(row, ["purchase_date", "supplier", "payment_status"])
            if not order:
                order = orders[code] = catalog.add(PurchaseOrder, purchase_code=code, batch_id=batch.id, **header)
            if mode == "update":
                for field, value in header.items():
                    setattr(order, field, value)
                order.modified_by = actor
            payload = dict(values(row, PURCHASE_FIELDS), line_key=key, line_code=row.get("line_id"))
            if "amount" not in payload:
                payload["amount"] = row["quantity"] * row["unit_cost"]
        elif kind == "returns":
            payload = values(row, "return_date order_code quantity refund".split())
            payload.update(order_code=row["order_id"], return_code=row["return_id"])
        else:
            payload = values(row, INVENTORY_FIELDS)
        target = changed_rows if ident else new_rows
        target.append((ident, order, product, payload))

    db.session.flush()
    for order, customer in pending:
        order.customer_id = customer.id
    db.session.flush()
    for offset in range(0, len(new_rows), 1000):
        block = [line_payload(order, product, data, actor, batch.id, company_id)
                 for _, order, product, data in new_rows[offset:offset + 1000]]
        for row in block:
            row["created_by"] = actor
        db.session.execute(insert(MODELS[kind]), block)
    for offset in range(0, len(changed_rows), 1000):
        block = [dict(line_payload(order, product, data, actor, batch.id, company_id), id=ident)
                 for ident, order, product, data in changed_rows[offset:offset + 1000]]
        db.session.execute(update(MODELS[kind]).where(MODELS[kind].company_id == company_id),
                           block, execution_options={"synchronize_session": False})
    for offset in range(0, len(errors), 1000):
        db.session.execute(insert(ImportErrorRow), [
            dict(error, company_id=company_id, batch_id=batch.id)
            for error in errors[offset:offset + 1000]])
    metrics["imported"] += len(new_rows)
    metrics["updated"] += len(changed_rows)
    batch.metrics = dict(metrics)
    return batch


def product_needs_details(catalog, row):
    product = catalog.products.get(row["product_id"])
    return bool(product and ((product.name == product.code and row.get("product_name"))
                             or (not product.category_id and row.get("category"))
                             or (not product.subcategory_id and row.get("subcategory"))))


def line_payload(order, product, data, actor, batch_id, company_id):
    payload = dict(data, product_id=product.id, modified_by=actor, batch_id=batch_id,
                   company_id=company_id, modified_at=utcnow())
    if order:
        payload["order_id"] = order.id
    return payload

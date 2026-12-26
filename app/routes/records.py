from datetime import date
from decimal import Decimal
from uuid import uuid4

import pandas as pd
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import delete, func, or_, select

from ..extensions import db
from ..models import (Category, Customer, Inventory, Product, Purchase, PurchaseOrder,
                      Return, Sale, SalesOrder, Subcategory)
from ..permissions import allowed, audit, request_company, require
from ..services.analytics import DIMENSIONS, date_filters, group_purchases, group_sales, purchase_base, sales_base, summary
from ..services.cleaning import FIELDS, REQUIRED, InputError, line_key, parse_value, validate
from ..services.importing import (INVENTORY_FIELDS, MODELS, ORDER_FIELDS, PURCHASE_FIELDS, SALE_FIELDS,
                                  Catalog, lock_company, values)

bp = Blueprint("records", __name__, url_prefix="/records")
TITLES = dict(sales="Sales Transactions", purchases="Purchase Transactions", products="Products",
              inventory="Inventory", returns="Returns and Refunds")
COLUMNS = {
    "sales": dict(order_code="Order", order_date="Order date", product="Product", category="Category",
                  units="Units", sales="Sales", profit="Profit", status="Status", region="Region"),
    "purchases": dict(purchase_code="Purchase", purchase_date="Purchase date", supplier="Supplier",
                      product="Product", quantity="Units", unit_cost="Unit cost", total="Expenditure"),
    "products": dict(code="Product code", name="Product", category="Category", subcategory="Subcategory",
                     active="Active"),
    "inventory": dict(product="Product", snapshot_date="Snapshot", opening="Opening", purchased="Purchased",
                      sold="Sold", returned="Returned", adjustment="Adjustment", available="Available", reorder_level="Reorder level",
                      stock_status="Stock status", valuation="Valuation"),
    "returns": dict(return_code="Return", order_code="Order", return_date="Return date", product="Product",
                    quantity="Units", refund="Refund"),
}


def query_records(kind, cid, args):
    if kind == "sales":
        base = sales_base(cid, args).c
        # Raw transaction columns stay visible for cancelled or returned orders.
        query = select(base.id, base.order_code, base.order_date, base.product, base.category,
                       Sale.quantity.label("units"), Sale.sales, Sale.profit, base.status, base.region,
                       base.product_code).join(Sale, (Sale.id == base.id) & (Sale.company_id == cid))
    elif kind == "purchases":
        base = purchase_base(cid, args).c
        query = select(base)
    elif kind == "products":
        query = select(Product.id, Product.code, Product.name, Product.active,
                       Category.name.label("category"), Subcategory.name.label("subcategory")
                       ).outerjoin(Category, (Category.id == Product.category_id) & (Category.company_id == cid)
                       ).outerjoin(Subcategory, (Subcategory.id == Product.subcategory_id) & (Subcategory.company_id == cid)
                       ).where(Product.company_id == cid)
        if args.get("status") in {"active", "inactive"}:
            query = query.where(Product.active == (args["status"] == "active"))
    elif kind == "returns":
        query = select(Return.id, Return.return_code, Return.order_code, Return.return_date,
                       Product.name.label("product"), Return.quantity, Return.refund
                       ).join(Product, (Product.id == Return.product_id) & (Product.company_id == cid)
                       ).where(Return.company_id == cid, *date_filters(Return.return_date, args))
    else:
        from sqlalchemy import case
        complete = (Inventory.opening.is_not(None) & Inventory.purchased.is_not(None) &
                    Inventory.sold.is_not(None) & Inventory.returned.is_not(None) &
                    Inventory.adjustment.is_not(None))
        stock = case((complete, Inventory.opening + Inventory.purchased - Inventory.sold +
                      Inventory.returned + Inventory.adjustment))
        status = case((stock <= 0, "Out of stock"), (stock <= Inventory.reorder_level, "Low stock"),
                      (stock.is_not(None), "Available"))
        query = select(Inventory.id, Product.name.label("product"), Inventory.snapshot_date,
                       Inventory.opening, Inventory.purchased, Inventory.sold, Inventory.returned,
                       Inventory.adjustment, stock.label("available"), Inventory.reorder_level,
                       status.label("stock_status"), (stock * Inventory.unit_cost).label("valuation")
                       ).join(Product, (Product.id == Inventory.product_id) & (Product.company_id == cid)
                       ).where(Inventory.company_id == cid, *date_filters(Inventory.snapshot_date, args))
    result = query.subquery()
    filtered = select(result)
    if kind == "inventory" and args.get("stock") in {"Low stock", "Out of stock", "Available"}:
        filtered = filtered.where(result.c.stock_status == args["stock"])
    if search := args.get("q", "").strip()[:150]:
        from sqlalchemy import String, cast
        filtered = filtered.where(or_(*[cast(result.c[name], String).ilike(f"%{search}%")
                                       for name in list(COLUMNS[kind])[:6]]))
    sort = args.get("sort")
    if sort in COLUMNS[kind]:
        order = result.c[sort].asc() if args.get("dir") == "asc" else result.c[sort].desc()
        return filtered.order_by(order, result.c.id.desc())
    return filtered.order_by(result.c.id.desc())


@bp.get("/<kind>")
@require("detail")
def index(kind):
    if kind not in TITLES:
        abort(404)
    company = request_company()
    try:
        query = query_records(kind, company.id, request.args)
    except InputError as exc:
        abort(400, str(exc))
    page = min(100000, max(1, request.args.get("page", 1, type=int)))
    per_page = 25
    count = db.session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.session.execute(query.limit(per_page).offset((page - 1) * per_page)).mappings().all()
    return render_template("records.html", title=TITLES[kind], kind=kind, company=company,
                           columns=COLUMNS[kind], rows=rows, page=page, pages=(count + per_page - 1) // per_page,
                           count=count, record_filters=(DIMENSIONS if kind == "sales" else
                               {key: DIMENSIONS[key] for key in ("product", "category", "subcategory")}))


def get_row(model, cid, ident):
    obj = db.session.scalar(select(model).where(model.company_id == cid, model.id == ident))
    if not obj:
        abort(404)
    return obj


@bp.route("/categories", methods=["GET", "POST"])
@require("write")
def categories():
    company = request_company()
    cid = company.id
    if request.method == "POST":
        kind = request.form.get("kind")
        if kind not in {"category", "subcategory"}:
            abort(400, "Choose category or subcategory.")
        try:
            name = parse_value(kind, request.form.get("name", ""))
        except ValueError as exc:
            abort(400, str(exc))
        if not name:
            abort(400, "Enter the category name.")
        lock_company(cid, current_user.id)
        ident = request.form.get("ident", type=int)
        model = Category if kind == "category" else Subcategory
        if ident:
            obj = get_row(model, cid, ident)
            obj.name, obj.modified_by = name, current_user.id
        else:
            fields = {"name": name}
            if kind == "subcategory":
                parent = get_row(Category, cid, request.form.get("parent_id", type=int))
                fields["category_id"] = parent.id
            obj = model(company_id=cid, created_by=current_user.id, modified_by=current_user.id, **fields)
            db.session.add(obj)
        db.session.flush()
        audit("Renamed category" if ident else "Created category", "Products", cid, obj.id)
        db.session.commit()
        flash("Category saved.", "success")
        return redirect(url_for("records.categories", company_id=cid))
    root = list(db.session.scalars(select(Category).where(Category.company_id == cid).order_by(Category.name)))
    children = {}
    for sub in db.session.scalars(select(Subcategory).where(Subcategory.company_id == cid).order_by(Subcategory.name)):
        children.setdefault(sub.category_id, []).append(sub)
    return render_template("categories.html", title="Product Categories", company=company,
                           root=root, children=children)


def row_fields(kind, cid, obj):
    if kind == "products":
        product = obj
    else:
        product = get_row(Product, cid, obj.product_id)
    data = dict(product_id=product.code, product_name=product.name)
    if product.category_id:
        data["category"] = get_row(Category, cid, product.category_id).name
    if product.subcategory_id:
        data["subcategory"] = get_row(Subcategory, cid, product.subcategory_id).name
    if kind == "sales":
        order = get_row(SalesOrder, cid, obj.order_id)
        data.update({field: getattr(order, field) for field in ORDER_FIELDS})
        data.update({field: getattr(obj, field) for field in SALE_FIELDS})
        data.update(order_id=order.order_code, line_id=obj.line_code, year=obj.source_year)
        if order.customer_id:
            customer = get_row(Customer, cid, order.customer_id)
            data.update(customer_id=customer.code if not customer.code.startswith("name:") else "",
                        customer_name=customer.name, segment=customer.segment)
    elif kind == "purchases":
        order = get_row(PurchaseOrder, cid, obj.order_id)
        data.update({field: getattr(obj, field) for field in PURCHASE_FIELDS})
        data.update(purchase_id=order.purchase_code, line_id=obj.line_code, supplier=order.supplier,
                    purchase_date=order.purchase_date, payment_status=order.payment_status)
    elif kind == "returns":
        data.update(return_id=obj.return_code, order_id=obj.order_code, return_date=obj.return_date,
                    quantity=obj.quantity, refund=obj.refund)
    elif kind == "inventory":
        data.update({field: getattr(obj, field) for field in INVENTORY_FIELDS})
    return data


def save(kind, cid, current, actor, row):
    lock_company(cid, actor)
    catalog = Catalog(cid, actor, None)
    if kind == "products":
        if current and current.code != row["product_id"]:
            raise InputError("Use the existing product code when editing a product.")
        if not current and row["product_id"] in catalog.products:
            raise InputError("This product code already exists. Edit its existing record.")
        result = catalog.product(row, edit=True)
        db.session.flush()
        return result
    product = catalog.product(row)
    db.session.flush()
    fields = dict(product_id=product.id)
    if kind in {"sales", "purchases"}:
        sale = kind == "sales"
        key_field = "order_id" if sale else "purchase_id"
        code_field = "order_code" if sale else "purchase_code"
        model = SalesOrder if sale else PurchaseOrder
        code = row[key_field]
        order = db.session.scalar(select(model).where(
            model.company_id == cid, getattr(model, code_field) == code))
        if current and (not order or order.id != current.order_id):
            raise InputError("Use the original order or purchase ID when editing a line.")
        names = ORDER_FIELDS if sale else ["purchase_date", "supplier", "payment_status"]
        header = {name: row.get(name) for name in names}
        if sale:
            customer = catalog.customer(row)
            db.session.flush()
            header["customer_id"] = customer.id if customer else None
        if not order:
            order = catalog.add(model, **{code_field: code}, **header)
            db.session.flush()
        elif current:
            for name, value in header.items():
                setattr(order, name, value)
            order.modified_by = actor
        fields.update({name: row.get(name) for name in (SALE_FIELDS if sale else PURCHASE_FIELDS)})
        if not sale and fields["amount"] is None:
            fields["amount"] = row["unit_cost"] * row["quantity"]
        if sale:
            fields["source_year"] = row.get("year")
        row["line_id"] = row.get("line_id") or (current.line_code if current else None)
        if not current and not row["line_id"]:
            row["line_id"] = uuid4().hex[:14]
        fields.update(order_id=order.id, line_code=row.get("line_id"),
                      line_key=current.line_key if current and not row.get("line_id") else line_key(kind, row))
    elif kind == "returns":
        fields.update(return_code=row["return_id"], order_code=row["order_id"], return_date=row["return_date"],
                      quantity=row["quantity"], refund=row.get("refund"))
    else:
        fields.update({name: row.get(name) for name in INVENTORY_FIELDS})
    result = current or catalog.add(MODELS[kind], **fields)
    if current:
        for name, value in fields.items():
            setattr(current, name, value)
        current.modified_by = actor
    db.session.flush()
    return result


@bp.get("/<kind>/<int:ident>")
@require("detail")
def detail(kind, ident):
    if kind not in TITLES:
        abort(404)
    company = request_company()
    obj = get_row(MODELS[kind], company.id, ident)
    related = None
    if kind == "products":
        from ..services.analytics import as_number
        sales = sales_base(company.id, request.args)
        period_sales = select(sales).where(sales.c.product_ref == obj.id).subquery()
        purchases = purchase_base(company.id, request.args)
        period_purchases = select(purchases).where(purchases.c.product_ref == obj.id).subquery()
        returns = db.session.execute(select(Return.return_date, Return.order_code, Return.quantity, Return.refund)
                   .where(Return.company_id == company.id, Return.product_id == obj.id,
                          *date_filters(Return.return_date, request.args))
                   .order_by(Return.return_date.desc()).limit(50)).all()
        related = dict(sales=group_sales(period_sales, "period", limit=36),
                       purchases=group_purchases(period_purchases, "period", limit=36), returns=returns)
        result = summary(period_sales, period_purchases, company.id, request.args)
        related["performance"] = {
            "Sales": result["sales"], "Net profit": result["profit"], "Units sold": result["units"],
            "Margin (%)": result["margin"], "Purchase expenditure": result["purchases"],
            "Realized unit price": result["sales"] / result["units"] if result["units"] else None,
        }
        related["trend"] = [{"month": row["label"], "sales": as_number(row["sales"]),
                             "profit": as_number(row["profit"])} for row in related["sales"]]
    return render_template("record_detail.html", title=TITLES[kind] + " / record", kind=kind,
                           company=company, ident=ident, data=row_fields(kind, company.id, obj), related=related)


@bp.route("/<kind>/new", methods=["GET", "POST"])
@bp.route("/<kind>/<int:ident>/edit", methods=["GET", "POST"])
@require("write")
def edit(kind, ident=None):
    if kind not in TITLES:
        abort(404)
    company = request_company()
    obj = get_row(MODELS[kind], company.id, ident) if ident else None
    data = row_fields(kind, company.id, obj) if obj else {}
    title = ("Edit " if ident else "Add ") + TITLES[kind].lower()
    errors = []
    if request.method == "POST":
        data = {name: request.form.get(name, "").strip() for name in FIELDS[kind]}
        frame = pd.DataFrame([data])
        rows, errors, metrics = validate(frame, kind, {key: key for key in FIELDS[kind]})
        if rows:
            try:
                result = save(kind, company.id, obj, current_user.id, rows[0][1])
                audit("Updated record" if ident else "Inserted record", TITLES[kind], company.id, result.id)
                db.session.commit()
                flash("Record saved.", "success")
                return redirect(url_for("records.detail", kind=kind, ident=result.id, company_id=company.id))
            except InputError as exc:
                db.session.rollback()
                errors = [dict(field="", correction=str(exc))]
        elif not errors:
            errors = [dict(field="", correction="Enter the required fields.")]
    return render_template("record_edit.html", title=title, kind=kind, ident=ident, company=company,
                           fields=FIELDS[kind], required=REQUIRED[kind], data=data, errors=errors), 400 if errors else 200


@bp.post("/<kind>/<int:ident>/delete")
@require("write")
def remove(kind, ident):
    if kind not in TITLES:
        abort(404)
    if kind != "products" and not allowed("super"):
        abort(403)
    company = request_company()
    lock_company(company.id, current_user.id)
    record = get_row(MODELS[kind], company.id, ident)
    if kind == "products":
        record.active = False
        record.modified_by = current_user.id
    else:
        db.session.delete(record)
    audit("Archived product" if kind == "products" else "Deleted record", TITLES[kind], company.id, ident)
    db.session.commit()
    flash("Product archived." if kind == "products" else "Record deleted.", "success")
    return redirect(url_for("records.index", kind=kind, company_id=company.id))


@bp.post("/<kind>/bulk-delete")
@require("super")
def bulk_remove(kind):
    if kind not in {"sales", "purchases", "returns", "inventory"}:
        abort(404)
    company = request_company()
    raw = request.form.getlist("ids")
    if not raw or len(raw) > 100 or not all(value.isdecimal() and len(value) < 10 for value in raw):
        abort(400, "Select 1 to 100 records to delete.")
    ids = {int(value) for value in raw}
    lock_company(company.id, current_user.id)
    model = MODELS[kind]
    count = db.session.execute(delete(model).where(model.company_id == company.id, model.id.in_(ids))).rowcount
    if count != len(ids):
        db.session.rollback()
        abort(404, "One or more records are unavailable in this company.")
    for ident in ids:
        audit("Deleted record", TITLES[kind], company.id, ident)
    db.session.commit()
    flash(f"Deleted {count} records.", "success")
    return redirect(url_for("records.index", kind=kind, company_id=company.id))

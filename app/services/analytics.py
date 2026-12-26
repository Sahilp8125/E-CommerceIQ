from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import String, and_, case, cast, extract, func, select

from ..extensions import db
from ..models import Category, Customer, Product, Purchase, PurchaseOrder, Return, Sale, SalesOrder, Subcategory
from .cleaning import InputError

DIMENSIONS = dict(category="Category", subcategory="Subcategory", product="Product", region="District",
                  country="Country", state="State", city="Village / town", market="Market",
                  segment="Customer segment", ship_mode="Shipping mode", payment="Payment method",
                  status="Order status", priority="Order priority")
GRAINS = dict(day="Daily", week="Weekly", month="Monthly", quarter="Quarterly", year="Yearly")
VIEWS = dict(executive="Executive Dashboard", sales="Sales Analytics", purchases="Purchase Analytics",
             profit="Profit and Loss", products="Product Analytics", customers="Customer Analytics",
             regions="District and Village Analytics", orders="Order Analytics",
             shipping="Shipping and Payment Analytics", insights="Smart Business Insights")
METRICS = {
    "sales": ("Total sales", "money", "Reported sales on recognized order lines."),
    "orders": ("Total orders", "number", "Distinct order IDs in scope."),
    "profit": ("Net profit", "money", "Signed reported profit, or profit from complete cost and expense fields."),
    "margin": ("Profit margin", "percent", "Net profit divided by sales when profit coverage is complete."),
    "units": ("Units sold", "number", "Quantity on recognized sales lines."),
    "purchases": ("Purchase expenditure", "money", "Purchase amounts plus separately entered charges."),
    "cogs": ("Cost of goods sold", "money", "Explicit COGS or unit cost times quantity for every recognized line."),
    "gross": ("Gross profit", "money", "Recognized sales minus complete COGS."),
    "positive": ("Positive profit", "money", "Sum of positive line profit where known."),
    "loss": ("Total loss", "money", "Absolute sum of negative line profit where known."),
    "discount": ("Average discount", "percent", "Unweighted mean of known line discounts."),
    "aov": ("Average order value", "money", "Recognized sales divided by distinct recognized orders."),
    "customers": ("Total customers", "number", "Distinct company-specific customers in scope."),
    "products": ("Total products", "number", "Distinct products on matching order lines."),
    "shipping": ("Shipping cost", "money", "Sum of known shipping costs on recognized lines."),
    "growth": ("Sales growth", "percent", "Change against the preceding equal-length date range."),
    "delivered": ("Delivered orders", "number", "Distinct orders with Delivered status."),
    "cancelled": ("Cancelled orders", "number", "Distinct orders with Cancelled status."),
    "returned": ("Returned orders", "number", "Orders with Returned status or a linked return in scope."),
    "pending": ("Pending orders", "number", "Distinct orders marked Pending."),
    "delivery_rate": ("Delivery success rate", "percent", "Delivered orders divided by distinct orders."),
    "cancel_rate": ("Cancellation rate", "percent", "Cancelled orders divided by distinct orders."),
    "return_rate": ("Return rate", "percent", "Returned orders divided by distinct orders."),
    "ship_avg": ("Average shipping cost", "money", "Mean known shipping cost per recognized line."),
    "ship_days": ("Average shipping time", "days", "Mean days from order to shipping across distinct orders."),
    "ratings": ("Average rating", "number", "Mean provided customer rating."),
    "repeat": ("Repeat customers", "number", "Customers with multiple recognized orders in scope."),
    "new": ("New customers", "number", "Customers whose earliest recognized order is in scope."),
    "purchase_orders": ("Purchase orders", "number", "Distinct purchases in scope."),
    "purchase_units": ("Purchased units", "number", "Purchased quantity in scope."),
    "suppliers": ("Suppliers", "number", "Distinct known suppliers in scope."),
    "categories": ("Categories sold", "number", "Distinct categories on matching sales lines."),
}
CARDS = {
    "executive": "sales orders profit margin units purchases cogs loss discount aov customers products shipping growth delivered cancelled returned",
    "sales": "sales orders units aov growth discount",
    "purchases": "purchases purchase_orders purchase_units suppliers",
    "profit": "profit margin positive loss gross cogs",
    "products": "products categories sales profit units margin",
    "customers": "customers new repeat aov ratings",
    "regions": "sales profit orders margin",
    "orders": "orders delivered pending cancelled returned delivery_rate cancel_rate return_rate",
    "shipping": "shipping ship_avg ship_days orders",
    "insights": "sales profit margin growth",
}


def as_number(value):
    return float(value) if isinstance(value, Decimal) else value


def ratio(value, denominator):
    return float(value / denominator * 100) if value is not None and denominator else None


def distinct(column):
    return func.count(func.distinct(column))


def range_values(args):
    try:
        start = date.fromisoformat(args["from"]) if args.get("from") else None
        end = date.fromisoformat(args["to"]) if args.get("to") else None
        if start and end and start > end:
            raise ValueError
        for key, low, high in (("month", 1, 12), ("quarter", 1, 4), ("year", 1900, 9998), ("fy", 1900, 9998)):
            if args.get(key) and not low <= int(args[key]) <= high:
                raise ValueError
        return start, end
    except (TypeError, ValueError):
        raise InputError("Check the date range, year, month, quarter, and financial year.") from None


def date_filters(column, args):
    start, end = range_values(args)
    filters = []
    if start:
        filters.append(column >= start)
    if end:
        filters.append(column <= end)
    for key in ("year", "month"):
        if args.get(key):
            filters.append(extract(key, column) == int(args[key]))
    if args.get("quarter"):
        month = 1 + 3 * (int(args["quarter"]) - 1)
        filters.append(extract("month", column).between(month, month + 2))
    if args.get("fy"):
        year = int(args["fy"])
        filters.extend((column >= date(year, 4, 1), column < date(year + 1, 4, 1)))
    return filters


def period(column, grain="month"):
    if grain not in GRAINS:
        raise InputError("Select a valid time interval.")
    if db.engine.dialect.name == "sqlite":
        if grain == "week":
            return func.date(column, "-6 days", "weekday 1")
        if grain == "quarter":
            return func.strftime("%Y", column) + " Q" + cast(
                ((cast(func.strftime("%m", column), db.Integer) - 1) // 3) + 1, String)
        return func.strftime({"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}[grain], column)
    if grain == "week":
        return func.to_char(func.date_trunc("week", column), "YYYY-MM-DD")
    return func.to_char(column, {"day": "YYYY-MM-DD", "month": "YYYY-MM",
                                 "quarter": 'YYYY "Q"Q', "year": "YYYY"}[grain])


def dimension_filters(columns, args):
    for key, column in columns.items():
        if value := args.get(key):
            yield (column == value) | (Product.code == value) if key == "product" else column == value


def sales_base(cid, args):
    dims = dict(category=Category.name, subcategory=Subcategory.name, product=Product.name,
                segment=Customer.segment, **{key: getattr(SalesOrder, key) for key in DIMENSIONS
                                             if key not in {"category", "subcategory", "product", "segment"}})
    cogs = func.coalesce(Sale.cogs, Sale.unit_cost * Sale.quantity)
    formula = case((and_(cogs.is_not(None), Sale.shipping_cost.is_not(None),
                         Sale.other_expenses.is_not(None)),
                    Sale.sales - cogs - Sale.shipping_cost - Sale.other_expenses))
    recognized = SalesOrder.status.is_(None) | ~SalesOrder.status.in_(["Cancelled", "Returned"])
    return select(
        Sale.id, SalesOrder.id.label("order_ref"), SalesOrder.order_code, SalesOrder.order_date,
        SalesOrder.ship_date, Customer.id.label("customer_ref"), Product.id.label("product_ref"),
        Product.code.label("product_code"), Product.category_id.label("category_ref"),
        Sale.discount, Sale.rating, Sale.profit.label("reported_profit"),
        case((recognized, func.coalesce(Sale.profit, formula))).label("profit"),
        case((recognized, cogs)).label("cogs"), case((recognized, Sale.sales)).label("sales"),
        case((recognized, Sale.quantity)).label("units"), case((recognized, Sale.shipping_cost)).label("shipping"),
        case((recognized, SalesOrder.id)).label("recognized_order"),
        *[value.label(key) for key, value in dims.items()]
    ).select_from(Sale).join(SalesOrder, (SalesOrder.id == Sale.order_id) & (SalesOrder.company_id == cid)
    ).join(Product, (Product.id == Sale.product_id) & (Product.company_id == cid)
    ).outerjoin(Customer, (Customer.id == SalesOrder.customer_id) & (Customer.company_id == cid)
    ).outerjoin(Category, (Category.id == Product.category_id) & (Category.company_id == cid)
    ).outerjoin(Subcategory, (Subcategory.id == Product.subcategory_id) & (Subcategory.company_id == cid)
    ).where(Sale.company_id == cid, *date_filters(SalesOrder.order_date, args),
            *dimension_filters(dims, args)).subquery()


def purchase_base(cid, args):
    dims = dict(product=Product.name, category=Category.name, subcategory=Subcategory.name)
    return select(
        Purchase.id, PurchaseOrder.id.label("order_ref"), PurchaseOrder.purchase_code,
        PurchaseOrder.purchase_date, PurchaseOrder.supplier, PurchaseOrder.payment_status,
        Product.id.label("product_ref"), Product.name.label("product"), Product.code.label("product_code"),
        Purchase.quantity, Purchase.unit_cost, Purchase.amount, Purchase.charges,
        (Purchase.amount + func.coalesce(Purchase.charges, 0)).label("total"),
    ).select_from(Purchase).join(PurchaseOrder, (PurchaseOrder.id == Purchase.order_id) & (PurchaseOrder.company_id == cid)
    ).join(Product, (Product.id == Purchase.product_id) & (Product.company_id == cid)
    ).outerjoin(Category, (Category.id == Product.category_id) & (Category.company_id == cid)
    ).outerjoin(Subcategory, (Subcategory.id == Product.subcategory_id) & (Subcategory.company_id == cid)
    ).where(Purchase.company_id == cid, *date_filters(PurchaseOrder.purchase_date, args),
            not any(args.get(key) for key in DIMENSIONS.keys() - dims.keys()),
            *dimension_filters(dims, args)).subquery()


def summary(base, purchase, cid, args):
    c, p = base.c, purchase.c
    positive = case((c.profit > 0, c.profit), else_=case((c.profit.is_not(None), 0)))
    negative = case((c.profit < 0, -c.profit), else_=case((c.profit.is_not(None), 0)))
    links = select(Return.order_code).where(Return.company_id == cid, *date_filters(Return.return_date, args))
    returned = (c.status == "Returned") | c.order_code.in_(links)
    result = dict(db.session.execute(select(
        func.sum(c.sales).label("sales"), distinct(c.order_ref).label("orders"),
        func.sum(c.units).label("units"), func.sum(c.profit).label("profit"),
        func.sum(c.cogs).label("cogs"), func.sum(positive).label("positive"), func.sum(negative).label("loss"),
        func.avg(c.discount).label("discount"), func.sum(c.shipping).label("shipping"),
        func.avg(c.shipping).label("ship_avg"), func.avg(c.rating).label("ratings"),
        distinct(c.customer_ref).label("customers"), distinct(c.product_ref).label("products"),
        distinct(c.category_ref).label("categories"), distinct(c.recognized_order).label("recognized_orders"),
        func.count(c.sales).label("sales_lines"), func.count(c.cogs).label("cost_lines"),
        func.count(c.profit).label("profit_lines"),
        func.count(case((and_(c.profit.is_not(None), c.reported_profit.is_not(None)), 1))).label("reported_lines"),
        func.min(c.order_date).label("coverage_from"), func.max(c.order_date).label("coverage_to"),
        distinct(case((c.status.is_not(None), c.order_ref))).label("known_status"),
        distinct(case((returned, c.order_ref))).label("returned"),
        *[distinct(case((c.status == label, c.order_ref))).label(label.lower())
          for label in ("Delivered", "Cancelled", "Pending")],
    )).mappings().one())
    result.update(db.session.execute(select(
        func.sum(p.total).label("purchases"), func.sum(p.quantity).label("purchase_units"),
        distinct(p.order_ref).label("purchase_orders"), distinct(p.supplier).label("suppliers"),
    )).mappings().one())
    if result["sales_lines"] != result["cost_lines"]:
        result["cogs"] = None
    sales, net, cogs = (result[key] for key in ("sales", "profit", "cogs"))
    result["gross"] = sales - cogs if sales is not None and cogs is not None else None
    result["margin"] = ratio(net, sales) if result["sales_lines"] == result["profit_lines"] else None
    result["aov"] = sales / result["recognized_orders"] if result["recognized_orders"] else None
    if result["discount"] is not None:
        result["discount"] *= 100
    if not result["known_status"]:
        for key in ("delivered", "cancelled", "pending"):
            result[key] = None
        if not result["returned"] and not db.session.scalar(links.limit(1)):
            result["returned"] = None
    for key, status in (("delivery_rate", "delivered"), ("cancel_rate", "cancelled"), ("return_rate", "returned")):
        result[key] = ratio(result[status], result["orders"])
    duration = (func.julianday(c.ship_date) - func.julianday(c.order_date)
                if db.engine.dialect.name == "sqlite" else c.ship_date - c.order_date)
    days = select(c.order_ref, func.max(duration).label("duration")).group_by(c.order_ref).subquery()
    result["ship_days"] = db.session.scalar(select(func.avg(days.c.duration)))
    customers = select(c.customer_ref, distinct(c.recognized_order).label("count"),
                       func.min(case((c.recognized_order.is_not(None), c.order_date))).label("first")
                       ).where(c.customer_ref.is_not(None)).group_by(c.customer_ref).subquery()
    older = select(SalesOrder.id).where(
        SalesOrder.company_id == cid, SalesOrder.customer_id == customers.c.customer_ref,
        SalesOrder.order_date < customers.c.first,
        (SalesOrder.status.is_(None) | ~SalesOrder.status.in_(["Cancelled", "Returned"])),
        select(Sale.id).where(Sale.company_id == cid, Sale.order_id == SalesOrder.id).exists(),
    ).exists()
    result["repeat"], result["new"] = db.session.execute(select(
        func.count(case((customers.c.count > 1, 1))),
        func.count(case(((customers.c.count > 0) & ~older, 1))),
    ).select_from(customers)).one()
    return result


def previous(cid, args, result):
    start, end = range_values(args)
    if not (start and end) and any(args.get(k) for k in ("year", "month", "quarter", "fy")):
        return None, {}
    start = start or result["coverage_from"]
    end = end or result["coverage_to"]
    if not start or not end or (start - date.min).days <= (end - start).days + 1:
        return None, {}
    earlier = {key: value for key, value in args.items() if key not in {"year", "month", "quarter", "fy"}}
    earlier["from"] = (start - (end - start) - timedelta(days=1)).isoformat()
    earlier["to"] = (start - timedelta(days=1)).isoformat()
    base = sales_base(cid, earlier)
    return base, summary(base, purchase_base(cid, earlier), cid, earlier)


def group_sales(base, dimension, measure="sales", limit=50, grain="month"):
    c = base.c
    if dimension == "period":
        label = period(c.order_date, grain)
    elif dimension == "product":
        label = c.product + " · " + c.product_code
    elif dimension == "customer":
        label = "Customer #" + cast(c.customer_ref, String)
    elif dimension == "order":
        label = c.order_code
    else:
        label = c[dimension]
    sales, profit, units, orders, shipping = (func.sum(c.sales), func.sum(c.profit), func.sum(c.units),
                                              distinct(c.order_ref), func.sum(c.shipping))
    value = dict(sales=sales, profit=profit, loss=case((profit < 0, -profit)), units=units,
                 orders=orders, shipping=shipping, customers=distinct(c.customer_ref),
                 cogs=case((func.count(c.cogs) == func.count(c.sales), func.sum(c.cogs))),
                 positive=func.sum(case((c.profit > 0, c.profit), else_=case((c.profit.is_not(None), 0)))),
                 line_loss=func.sum(case((c.profit < 0, -c.profit), else_=case((c.profit.is_not(None), 0)))))[measure]
    selection = c.product_code if dimension == "product" else label
    query = select(label.label("label"), selection.label("filter_value"), value.label("value"),
                   sales.label("sales"), profit.label("profit"), units.label("units"), orders.label("orders"),
                   func.avg(c.discount).label("discount"), shipping.label("shipping"),
                   distinct(c.recognized_order).label("recognized"), func.avg(c.rating).label("rating"),
                   func.count(c.sales).label("sales_lines"), func.count(c.profit).label("profit_lines")
                   ).where(label.is_not(None)).group_by(label, selection).having(value.is_not(None))
    ordering = [label.desc()] if dimension == "period" else [value.desc() if limit > 0 else value.asc(), label]
    rows = [dict(row) for row in db.session.execute(query.order_by(*ordering).limit(abs(limit))).mappings()]
    for row in rows:
        row["margin"] = ratio(row["profit"], row["sales"]) if row["sales_lines"] == row["profit_lines"] else None
        row["aov"] = row["sales"] / row["recognized"] if row["recognized"] else None
        if row["discount"] is not None:
            row["discount"] *= 100
    return rows[::-1] if dimension == "period" else rows


def group_purchases(base, dimension, grain="month", limit=50):
    c = base.c
    label = {"period": period(c.purchase_date, grain), "supplier": c.supplier,
             "product": c.product + " · " + c.product_code}[dimension]
    total = func.sum(c.total)
    query = select(label.label("label"), total.label("value"), func.sum(c.quantity).label("units"),
                   func.avg(c.unit_cost).label("unit_cost"), distinct(c.order_ref).label("orders")
                   ).where(label.is_not(None)).group_by(label)
    ordering = [label.desc()] if dimension == "period" else [total.desc(), label]
    rows = [dict(row) for row in db.session.execute(query.order_by(*ordering).limit(limit)).mappings()]
    return rows[::-1] if dimension == "period" else rows


def options(cid):
    c = sales_base(cid, {}).c
    return {key: list(db.session.scalars(select(c[key]).where(c[key].is_not(None))
                                        .distinct().order_by(c[key]).limit(300))) for key in DIMENSIONS}

from sqlalchemy import extract, func, select

from ..extensions import db
from .analytics import (CARDS, DIMENSIONS, METRICS, as_number, group_purchases, group_sales,
                        period, previous, purchase_base, ratio, sales_base, summary)

CHARTS = {
    "executive": [
        ("Sales over time", "period", "sales", "line", 400),
        ("Sales by category", "category", "sales", "donut", 10),
        ("Net profit over time", "period", "profit", "area", 400),
        ("Sales by district", "region", "sales", "bar", 12),
        ("Sales and purchase expenditure", "mix", "purchases", "group", 36),
        ("Sales and cost of goods sold", "mix", "cogs", "group", 36),
        ("Positive profit and loss", "summary", "profit", "bar", 2),
        ("Top 10 products by sales", "product", "sales", "bar", 10),
        ("Top 5 loss-making products", "product", "loss", "bar", 5),
        ("Sales by market", "market", "sales", "bar", 12),
        ("Customer segments", "segment", "sales", "donut", 10),
        ("Order status", "status", "orders", "donut", 10),
        ("Payment methods", "payment", "orders", "donut", 10),
        ("Shipping modes", "ship_mode", "orders", "bar", 10)],
    "sales": [
        ("Sales and previous period", "period", "sales", "line", 400),
        ("Sales by category", "category", "sales", "donut", 10),
        ("Sales by district", "region", "sales", "bar", 12),
        ("Sales by market", "market", "sales", "bar", 12),
        ("Sales by customer segment", "segment", "sales", "bar", 10),
        ("Top-selling products", "product", "sales", "treemap", 10),
        ("Lowest-selling products", "product", "sales", "bar", -10),
        ("Monthly category mix", "category_mix", "sales", "stack", 20),
        ("Sales by month and year", "heat", "sales", "heatmap", 20)],
    "purchases": [
        ("Purchase expenditure over time", "p:period", "value", "line", 400),
        ("Purchase expenditure by supplier", "p:supplier", "value", "bar", 15),
        ("Purchase expenditure by product", "p:product", "value", "bar", 15),
        ("Sales and purchases", "mix", "purchases", "group", 36),
        ("Average purchase unit price", "p:period", "unit_cost", "line", 400)],
    "profit": [
        ("Monthly profit and loss", "period", "profit", "line", 400),
        ("Positive profit and loss", "summary", "profit", "bar", 2),
        ("Most profitable products", "product", "profit", "bar", 10),
        ("Loss-making products", "product", "loss", "bar", 10),
        ("Category profit", "category", "profit", "bar", 15),
        ("Subcategory profit", "subcategory", "profit", "bar", 15),
        ("District profit", "region", "profit", "bar", 15),
        ("Negative-profit orders", "order", "loss", "bar", 15),
        ("Discount versus profitability", "scatter", "discount", "scatter", 200),
        ("Shipping cost versus profitability", "scatter", "shipping", "scatter", 200)],
    "products": [
        ("Top products by sales", "product", "sales", "bar", 10),
        ("Top products by units", "product", "units", "bar", 10),
        ("Top products by profit", "product", "profit", "bar", 10),
        ("Bottom products by sales", "product", "sales", "bar", -10),
        ("Loss-making products", "product", "loss", "bar", 10),
        ("Category sales", "category", "sales", "donut", 10),
        ("Category profit", "category", "profit", "bar", 15),
        ("Subcategory performance", "subcategory", "sales", "bar", 15)],
    "customers": [
        ("Customer segment mix", "segment", "customers", "donut", 12),
        ("Customers by country", "country", "customers", "bar", 12),
        ("Top customers by sales", "customer", "sales", "bar", 10),
        ("Top customers by profit", "customer", "profit", "bar", 10),
        ("Customer purchase frequency", "customer", "orders", "bar", 15)],
    "regions": [
        ("District sales", "region", "sales", "bar", 20),
        ("Market contribution", "market", "sales", "donut", 15),
        ("Country sales", "country", "sales", "bar", 20),
        ("Country sales map", "country", "sales", "geo", 100),
        ("State sales", "state", "sales", "bar", 20),
        ("Village and town sales", "city", "sales", "bar", 20),
        ("District profit", "region", "profit", "bar", 20)],
    "orders": [
        ("Orders over time", "period", "orders", "line", 400),
        ("Order status", "status", "orders", "donut", 10),
        ("Order priority", "priority", "orders", "bar", 12),
        ("Shipping modes", "ship_mode", "orders", "bar", 12),
        ("Payment methods", "payment", "orders", "donut", 12)],
    "shipping": [
        ("Shipping methods", "ship_mode", "orders", "bar", 12),
        ("Payment methods", "payment", "orders", "donut", 12),
        ("Shipping costs over time", "period", "shipping", "line", 400),
        ("Shipping cost by region", "region", "shipping", "bar", 12)],
    "insights": [],
}
TABLES = dict(sales="period", purchases="p:product", profit="product", products="product",
              customers="customer", regions="region", orders="status", shipping="ship_mode")


def cards(view, result, prior=None):
    output = []
    for key in CARDS[view].split():
        label, fmt, definition = METRICS[key]
        before, value = (prior or {}).get(key), result.get(key)
        change = ratio(value - before, abs(before)) if before is not None and value is not None else None
        output.append(dict(key=key, label=label, format=fmt, definition=definition,
                           value=as_number(value), change=change))
    return output


def pack(name, rows, value="value"):
    return dict(name=name, labels=[row["label"] for row in rows],
                values=[as_number(row[value]) for row in rows],
                filters=[row.get("filter_value", row["label"]) for row in rows])


def chart_series(view, dimension, metric, base, purchases, totals, prior_base, grain, limit):
    c = base.c
    if dimension.startswith("p:"):
        rows = group_purchases(purchases, dimension[2:], grain, limit)
        return [pack("Purchase expenditure" if metric == "value" else "Average unit cost", rows, metric)]
    if dimension == "summary":
        return [dict(name="Amount", labels=["Positive profit", "Loss"],
                     values=[as_number(totals["positive"]), as_number(totals["loss"])])]
    if dimension == "mix":
        sale = group_sales(base, "period", "sales", limit)
        other = (group_purchases(purchases, "period", limit=limit) if metric == "purchases"
                 else group_sales(base, "period", "cogs", limit))
        date_labels = sorted({r["label"] for r in sale + other})
        series = []
        for name, rows in (("Recognized sales", sale), (METRICS[metric][0], other)):
            amounts = {row["label"]: as_number(row["value"]) for row in rows}
            series.append(dict(name=name, labels=date_labels, values=[amounts.get(label) for label in date_labels]))
        return series
    if dimension == "scatter":
        axis = c.discount * 100 if metric == "discount" else c.shipping
        rows = db.session.execute(select(axis, c.profit).where(axis.is_not(None), c.profit.is_not(None))
                                  .order_by(c.order_date.desc(), c.id.desc()).limit(limit)).all()
        return [dict(name="Recent order lines", labels=[as_number(x) for x, _ in rows],
                     values=[as_number(y) for _, y in rows])]
    if dimension in {"heat", "category_mix"}:
        x, y = (extract("month", c.order_date), extract("year", c.order_date)) if dimension == "heat" else (
            period(c.order_date), c.category)
        rows = db.session.execute(select(x, y, func.sum(c.sales)).where(y.is_not(None), c.sales.is_not(None))
                                  .group_by(x, y)).all()
        labels = sorted({a for a, _, _ in rows})[-36:]
        groups = sorted({b for _, b, _ in rows})[-limit:]
        lookup = {(a, b): as_number(amount) for a, b, amount in rows}
        return [dict(name=str(b), labels=[str(a) for a in labels], values=[lookup.get((a, b)) for a in labels])
                for b in groups]
    series = [pack("Current period" if view == "sales" and dimension == "period" else
                   METRICS.get(metric, (metric.title(),))[0],
                   group_sales(base, dimension, metric, limit, grain))]
    if view == "sales" and dimension == "period" and prior_base is not None:
        series.append(pack("Previous period", group_sales(prior_base, dimension, metric, limit, grain)))
    if view == "profit" and dimension == "period":
        series.extend(pack(name, group_sales(base, dimension, key, limit, grain))
                      for name, key in (("Positive profit", "positive"), ("Loss", "line_loss")))
    return series


def observations(base, result, currency, grain, previous_base=None):
    if not result["orders"]:
        return []
    window = f"{result['coverage_from']} to {result['coverage_to']}"
    rules = [
        ("Highest sales period", "period", "sales", 400, None),
        ("Lowest sales period", "period", "sales", 400, None),
        ("Most profitable product", "product", "profit", 1, None),
        ("Largest product loss", "product", "loss", 1, "Review price, discount, product cost and shipping expense."),
        ("Lowest-sales region", "region", "sales", -1, "Check demand, product mix and operating costs."),
        ("Highest-sales region", "region", "sales", 1, None),
        ("Largest customer contribution", "customer", "sales", 1, "Review retention opportunities."),
        ("Most used shipping mode", "ship_mode", "orders", 1, None),
        ("Best-selling product", "product", "sales", 1, "Check stock coverage against recent sales volume."),
    ]
    output = []
    for title, dim, metric, limit, recommendation in rules:
        rows = group_sales(base, dim, metric, limit, grain)
        if not rows:
            continue
        choose = min if title.startswith("Lowest") else max
        row = choose(rows, key=lambda row: row["value"]) if dim == "period" else rows[0]
        amount = (f"{row['value']:,} orders" if metric == "orders" else
                  f"{currency} {row['value']:,.2f}")
        output.append(dict(title=title, observation=f"{row['label']} · {amount}",
                           period=window, recommendation=recommendation))
    c = base.c
    avg = func.avg(c.discount)
    discount = db.session.execute(select(c.category, avg).where(c.category.is_not(None), c.discount.is_not(None))
                                  .group_by(c.category).order_by(avg.desc()).limit(1)).first()
    if discount:
        output.append(dict(title="Highest average discount", observation=f"{discount[0]} · {discount[1]*100:.1f}%",
                           period=window, recommendation="Review discount alongside category margin."))
    categories = group_sales(base, "category", "sales", 250)
    complete = [row for row in categories if row["margin"] is not None and row["margin"] < 10]
    if complete:
        weakest = min(complete, key=lambda row: row["margin"])
        output.append(dict(title="Low-margin category", observation=f"{weakest['label']} · {weakest['margin']:.1f}%",
                           period=window, recommendation="Review costs and discount levels for this category."))
    if previous_base is not None:
        prior = {row["filter_value"]: row["sales"] for row in
                 group_sales(previous_base, "product", "sales", 250)}
        changes = []
        for row in group_sales(base, "product", "sales", 250):
            earlier = prior.get(row["filter_value"])
            if earlier and row["sales"] < earlier:
                changes.append((ratio(row["sales"] - earlier, earlier), row))
        if changes:
            decline, row = min(changes, key=lambda item: item[0])
            output.append(dict(title="Declining product sales",
                               observation=f"{row['label']} · {decline:.1f}% vs prior period",
                               period=window, recommendation="Review product availability and recent demand."))
    return output


def analytics(company, args, view):
    grain = args.get("grain") or "month"
    base, purchase = sales_base(company.id, args), purchase_base(company.id, args)
    result = summary(base, purchase, company.id, args)
    prior_base, prior = previous(company.id, args, result)
    if result["sales"] is not None and prior.get("sales"):
        result["growth"] = ratio(result["sales"] - prior["sales"], abs(prior["sales"]))
    charts = []
    for i, (title, dim, metric, style, limit) in enumerate(CHARTS[view]):
        series = chart_series(view, dim, metric, base, purchase, result, prior_base, grain, limit)
        charts.append(dict(id=f"chart-{i}", title=title, style=style, series=series,
                           dimension=dim if dim in DIMENSIONS else None,
                           format="number" if metric in {"orders", "units", "customers"} else "money"))
    dim = TABLES.get(view)
    if dim == "p:product":
        table = group_purchases(purchase, "product", grain)
    elif dim:
        table = group_sales(base, dim, "orders" if dim in {"status", "ship_mode"} else "sales", 50, grain)
    else:
        table = []
    return dict(cards=cards(view, result, prior), charts=charts, currency=company.currency,
                metrics={key: as_number(value) for key, value in result.items()},
                coverage=dict(from_date=result["coverage_from"], to_date=result["coverage_to"],
                              profit=result["profit_lines"], reported=result["reported_lines"],
                              cogs=result["cost_lines"], recognized=result["sales_lines"],
                              known_status=result["known_status"], orders=result["orders"]),
                insights=observations(base, result, company.currency, grain, prior_base)
                if view in {"executive", "insights"} else [],
                table=[{key: as_number(value) for key, value in row.items()} for row in table],
                table_kind=dim)

from itertools import islice

from flask import Blueprint, abort, render_template, request
from sqlalchemy import func, select

from ..extensions import db
from ..models import Batch
from ..permissions import allowed, audit, request_company, require
from ..services.analytics import DIMENSIONS, GRAINS, METRICS, date_filters, group_purchases, group_sales, options, purchase_base, sales_base, summary
from ..services.cleaning import InputError, KINDS
from ..services.dashboards import observations
from ..services.reporting import download, format_cell
from .dashboard import comparison
from .records import COLUMNS, TITLES, query_records

bp = Blueprint("reports", __name__, url_prefix="/reports")
REPORTS = dict(executive="Executive business summary", sales="Company sales report", monthly="Monthly sales",
               products="Product sales", categories="Category sales", purchases="Purchase report",
               profit="Profit and loss", losses="Loss-making products", customers="Customer analysis",
               regions="Region sales", orders="Order analysis", comparison="Company comparison",
               quality="Data quality", uploads="Upload history")
DIM_REPORTS = dict(monthly=("period", "sales"), products=("product", "sales"), categories=("category", "sales"),
                   losses=("product", "loss"), customers=("customer", "sales"), regions=("region", "sales"),
                   orders=("status", "orders"))


@bp.get("")
@require("report")
def index():
    company = request_company()
    choices = {key: name for key, name in REPORTS.items()
               if (key != "comparison" or allowed("super")) and (key not in {"quality", "uploads"} or allowed("write"))}
    return render_template("reports.html", title="Generate Reports", company=company, reports=choices,
                           dimensions=DIMENSIONS, options=options(company.id), grains=GRAINS)


def source(kind, company, args, export=False):
    if export or kind == "sales":
        if kind not in COLUMNS:
            abort(404)
        cols = COLUMNS[kind]
        query = db.session.execute(query_records(kind, company.id, args).execution_options(yield_per=1000)).mappings()
        return list(cols.values()), ([row[name] for name in cols] for row in query)
    if kind in {"uploads", "quality"}:
        if not allowed("write"):
            abort(403)
        query = select(Batch).where(Batch.company_id == company.id,
                                   *date_filters(func.date(Batch.created_at), args)).order_by(Batch.id.desc())
        batches = db.session.scalars(query)
        fields = ["total", "valid", "invalid", "duplicates", "existing", "missing",
                  "imported", "updated", "skipped", "completeness"]
        return ["Batch", "File", "Dataset", "Mode", "Date", *[key.title() for key in fields]], (
            [b.id, b.filename, KINDS[b.kind], b.mode, b.created_at, *[b.metrics.get(f) for f in fields]] for b in batches)
    if kind == "comparison":
        if not allowed("super"):
            abort(403)
        rows = comparison(args)
        fields = "sales orders profit loss purchases margin growth products units aov shipping discount".split()
        return ["Company", "Currency", "Sales rank in currency", *[METRICS[k][0] for k in fields], "Coverage from", "Coverage to", "Leading categories"], (
            [row["name"], row["currency"], row.get("sales_rank"), *[row.get(k) for k in fields], row["coverage_from"], row["coverage_to"],
             ", ".join(row["top_categories"])] for row in rows)
    sales, purchases = sales_base(company.id, args), purchase_base(company.id, args)
    if kind == "purchases":
        by = group_purchases(purchases, "product", limit=10000)
        return ["Product", "Expenditure", "Quantity", "Average unit cost", "Purchases"], (
            [row["label"], row["value"], row["units"], row["unit_cost"], row["orders"]] for row in by)
    if kind in DIM_REPORTS:
        dimension, measure = DIM_REPORTS[kind]
        rows = group_sales(sales, dimension, measure, limit=10000, grain=args.get("grain", "month"))
        return [dimension.title(), "Order count" if measure == "orders" else "Loss" if measure == "loss" else "Sales",
                "Profit", "Units", "Orders", "Margin %", "Average order value", "Average rating"], (
            [row[k] for k in ("label", "value", "profit", "units", "orders", "margin", "aov", "rating")] for row in rows)
    result = summary(sales, purchases, company.id, args)
    keys = ("sales orders units purchases cogs profit loss margin discount aov customers products shipping"
            if kind == "executive" else "sales cogs gross positive loss profit margin").split()
    return ["Metric", "Value", "Unit", "Calculation"], ([METRICS[key][0], result.get(key),
            company.currency if METRICS[key][1] == "money" else METRICS[key][1], METRICS[key][2]] for key in keys)


def report_response(kind, fmt, export=False):
    if fmt not in {"csv", "xlsx", "pdf", "print"}:
        abort(404)
    if kind not in (TITLES if export else REPORTS):
        abort(404)
    company = request_company()
    title = TITLES[kind] if export else REPORTS[kind]
    args = request.args
    # Record the authorized request before opening a streaming database cursor.
    audit("Generated report", "Reports", company.id, f"{kind}.{fmt}")
    db.session.commit()
    try:
        headers, rows = source(kind, company, args, export)
        if kind != "comparison":
            monetary = {"Sales", "Profit", "Loss", "Expenditure", "Average unit cost", "Unit cost",
                        "Valuation", "Refund", "Average order value"}
            headers = [f"{label} ({company.currency})" if label in monetary else label for label in headers]
        range_text = f"{args.get('from', 'Earliest available')} to {args.get('to', 'Latest available')}"
        extras = []
        headline = ""
        if fmt in {"pdf", "print"} and kind not in {"comparison", "uploads", "quality"}:
            sales = sales_base(company.id, args)
            result = summary(sales, purchase_base(company.id, args), company.id, args)
            headline = "  |  ".join(f"{METRICS[k][0]} {format_cell(result.get(k))}" for k in ("sales", "orders", "profit"))
            extras = observations(sales, result, company.currency, args.get("grain", "month"))[:4]
        label = "Selected companies" if kind == "comparison" else (
            f"{company.name} · {company.currency}")
        if fmt == "print":
            return render_template("print.html", title=title, report_company=label, date_range=range_text,
                                   headers=headers, rows=list(islice(rows, 250)), summary=headline,
                                   insights=extras, format_cell=format_cell)
        return download(fmt, f"commerceiq-{kind}", headers, rows,
                        dict(title=title, company=label, range=range_text, summary=headline, insights=extras,
                             chart=kind in DIM_REPORTS or kind == "purchases"))
    except InputError as exc:
        abort(400, str(exc))


@bp.get("/download/<kind>.<fmt>")
@require("report")
def export(kind, fmt):
    return report_response(kind, fmt)


@bp.get("/records/<kind>.<fmt>")
@require("report")
def records_export(kind, fmt):
    return report_response(kind, fmt, export=True)

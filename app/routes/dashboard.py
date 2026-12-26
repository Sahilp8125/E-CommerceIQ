from flask import Blueprint, abort, redirect, render_template, request, session, url_for
from sqlalchemy import func, select

from ..extensions import db
from ..models import Company
from ..permissions import allowed, companies, company_scope, request_company, require
from ..services.analytics import DIMENSIONS, GRAINS, VIEWS, as_number, group_sales, options, previous, purchase_base, ratio, sales_base, summary
from ..services.cleaning import InputError
from ..services.dashboards import analytics

bp = Blueprint("dashboard", __name__)
READ_ONLY_VIEWS = {"executive", "sales", "products", "insights"}


def check_view(key):
    if key not in VIEWS:
        abort(404)
    if key not in READ_ONLY_VIEWS and not allowed("detail"):
        abort(403)


@bp.post("/company/select")
@require("view")
def choose():
    company = company_scope(request.form.get("company_id"))
    session["company_id"] = company.id
    view = request.form.get("view", "executive")
    return redirect(url_for("dashboard.view", key=view if view in VIEWS else "executive"))


@bp.get("/")
@require("view")
def home():
    return view("executive")


@bp.get("/analytics/<key>")
@require("view")
def view(key):
    check_view(key)
    accessible = companies()
    if not accessible:
        return render_template("empty.html", title=VIEWS[key],
                               message="No active company is assigned to this account.")
    company = request_company()
    return render_template("dashboard.html", view=key, title=VIEWS[key], company=company,
                           views=VIEWS, dimensions=DIMENSIONS, grains=GRAINS,
                           options=options(company.id))


@bp.get("/api/analytics/<key>")
@require("view")
def api(key):
    check_view(key)
    company = request_company()
    try:
        return analytics(company, request.args, key)
    except InputError as err:
        abort(400, str(err))


def comparison(args):
    selected = args.getlist("companies")
    if selected:
        if len(selected) > 12:
            raise InputError("Compare up to 12 companies at a time.")
        chosen = list({str(value): company_scope(value) for value in selected}.values())
    else:
        chosen = companies()[:3]
    if len(chosen) < 2:
        raise InputError("Select at least two active companies.")
    output = []
    for company in chosen:
        sale = sales_base(company.id, args)
        result = summary(sale, purchase_base(company.id, args), company.id, args)
        _, prior = previous(company.id, args, result)
        if result["sales"] is not None and prior.get("sales"):
            result["growth"] = ratio(result["sales"] - prior["sales"], prior["sales"])
        categories = group_sales(sale, "category", "sales", 3)
        output.append(dict(id=company.id, name=company.name, sample=company.sample,
                           currency=company.currency, top_categories=[row["label"] for row in categories],
                           **{key: as_number(value) for key, value in result.items()}))
    for currency in {row["currency"] for row in output}:
        ranked = sorted((row for row in output if row["currency"] == currency and row["sales"] is not None),
                        key=lambda row: (-row["sales"], row["name"]))
        previous_amount, previous_rank = None, None
        for rank, row in enumerate(ranked, start=1):
            if row["sales"] != previous_amount:
                previous_rank, previous_amount = rank, row["sales"]
            row["sales_rank"] = previous_rank
    return output


@bp.get("/comparison")
@require("super")
def compare():
    return render_template("comparison.html", title="Company Comparison", companies=companies(),
                           dimensions=DIMENSIONS, grains=GRAINS)


@bp.get("/api/comparison")
@require("super")
def compare_api():
    try:
        return {"companies": comparison(request.args)}
    except InputError as err:
        abort(400, str(err))

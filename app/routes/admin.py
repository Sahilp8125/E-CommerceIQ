import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import delete, func, select

from ..extensions import db
from ..models import Access, Audit, Company, Sale, Setting, User
from ..permissions import ROLES, allowed, audit, companies, company_scope, require
from ..services.analytics import purchase_base, sales_base, summary
from .auth import password_error

bp = Blueprint("admin", __name__, url_prefix="/admin")
COMPANY_FIELDS = dict(name=("Company name", 160), code=("Company code", 30), logo=("Logo URL", 500),
                      industry=("Industry", 100), company_type=("Company type", 80), email=("Email", 254),
                      phone=("Contact number", 40), address=("Address", 500), website=("Website", 500),
                      currency=("Currency code", 3))


@bp.get("/companies")
@require("super")
def company_list():
    query = select(Company)
    search = request.args.get("q", "").strip()[:150]
    status = request.args.get("status")
    if search:
        query = query.where(Company.name.ilike(f"%{search}%") | Company.code.ilike(f"%{search}%"))
    if status in {"active", "inactive"}:
        query = query.where(Company.active == (status == "active"))
    page = db.paginate(query.order_by(Company.name), per_page=25, error_out=False)
    cids = [company.id for company in page.items]
    users = dict(db.session.execute(select(Access.company_id, func.count(Access.user_id))
                    .where(Access.company_id.in_(cids)).group_by(Access.company_id)).all())
    lines = dict(db.session.execute(select(Sale.company_id, func.count(Sale.id))
                    .where(Sale.company_id.in_(cids)).group_by(Sale.company_id)).all())
    return render_template("companies.html", title="Company Management", page=page, users=users, lines=lines)


@bp.get("/companies/<int:ident>")
@require("super")
def company_details(ident):
    company = db.get_or_404(Company, ident)
    result = summary(sales_base(ident, {}), purchase_base(ident, {}), ident, {})
    return render_template("company_details.html", title=company.name, company=company, result=result,
                           fields=COMPANY_FIELDS)


@bp.route("/companies/new", methods=["GET", "POST"])
@bp.route("/companies/<int:ident>/edit", methods=["GET", "POST"])
@require("super")
def company_edit(ident=None):
    obj = db.get_or_404(Company, ident) if ident else None
    title = "Edit company" if obj else "Add company"
    if request.method == "POST":
        values = {key: request.form.get(key, "").strip() for key in COMPANY_FIELDS}
        values["code"] = values["code"].upper()
        values["currency"] = values["currency"].upper()
        if (not values["name"] or not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,29}", values["code"])
            or not re.fullmatch(r"[A-Z]{3}", values["currency"])
            or any(len(values[k]) > size for k, (_, size) in COMPANY_FIELDS.items())):
            abort(400, "Enter a name, a valid company code, and a three-letter currency code.")
        active = "active" in request.form
        sample = "sample" in request.form
        if not obj:
            obj = Company(created_by=current_user.id)
            db.session.add(obj)
        for field, value in values.items():
            setattr(obj, field, value or None)
        obj.modified_by, obj.active, obj.sample = current_user.id, active, sample
        db.session.flush()
        audit("Updated company" if ident else "Created company", "Companies", obj.id, obj.id)
        db.session.commit()
        flash("Company saved.", "success")
        return redirect(url_for("admin.company_details", ident=obj.id))
    return render_template("company_edit.html", title=title, obj=obj, fields=COMPANY_FIELDS)


def user_query():
    query = select(User)
    if not allowed("super"):
        accessible = [company.id for company in companies()]
        query = query.where(
            User.role.in_(["company_analyst", "company_viewer"]),
            select(Access.user_id).where(Access.user_id == User.id, Access.company_id.in_(accessible)).exists(),
            ~select(Access.user_id).where(Access.user_id == User.id, Access.company_id.not_in(accessible)).exists(),
        )
    return query


@bp.get("/users")
@require("users")
def user_list():
    role = request.args.get("role")
    search = request.args.get("q", "").strip()[:150]
    query = user_query()
    if role in ROLES:
        query = query.where(User.role == role)
    if search:
        query = query.where(User.name.ilike(f"%{search}%") | User.email.ilike(f"%{search}%"))
    if request.args.get("company_id"):
        company = company_scope(request.args["company_id"])
        query = query.where(select(Access.user_id).where(
            Access.user_id == User.id, Access.company_id == company.id).exists())
    page = db.paginate(query.order_by(User.name), per_page=25, error_out=False)
    ids = [user.id for user in page.items]
    assignments = {}
    for ident, name in db.session.execute(select(Access.user_id, Company.name).join(
            Company, Company.id == Access.company_id).where(Access.user_id.in_(ids)).order_by(Company.name)):
        assignments.setdefault(ident, []).append(name)
    return render_template("users.html", title="User Management", page=page, assignments=assignments, roles=ROLES)


@bp.route("/users/new", methods=["GET", "POST"])
@bp.route("/users/<int:ident>/edit", methods=["GET", "POST"])
@require("users")
def user_edit(ident=None):
    obj = db.session.scalar(user_query().where(User.id == ident)) if ident else None
    if ident and not obj:
        abort(404)
    roles = ROLES if allowed("super") else {key: ROLES[key] for key in ("company_analyst", "company_viewer")}
    active_companies = (list(db.session.scalars(select(Company).order_by(Company.name)))
                        if allowed("super") else companies())
    assigned = list(db.session.scalars(select(Access.company_id).where(Access.user_id == ident))) if ident else []
    if request.method == "POST":
        name, email, username = [request.form.get(key, "").strip() for key in ("name", "email", "username")]
        role, password = request.form.get("role"), request.form.get("password", "")
        if (role not in roles or not 1 <= len(name) <= 120 or len(email) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
            or (username and not re.fullmatch(r"[a-zA-Z0-9_.-]{2,80}", username))):
            abort(400, "Check the name, email address, username and role.")
        if (not obj or password) and (problem := password_error(password)):
            abort(400, problem)
        try:
            company_id = int(request.form.get("company_id", "") or 0)
        except ValueError:
            abort(400, "Select a valid company.")
        if role != "super_admin" and company_id not in {company.id for company in active_companies}:
            abort(403, "Choose a company this account is authorized to manage.")
        active = "active" in request.form
        if obj and obj.id == current_user.id and (not active or role != obj.role or password):
            abort(400, "Use account settings for your own password. Your current role and status must stay active.")
        old_role = obj.role if obj else None
        if not obj:
            obj = User(created_by=current_user.id, session_version=1)
            db.session.add(obj)
        if ident and (role != obj.role or active != obj.active or password or
                      (role != "super_admin" and assigned != [company_id])):
            obj.session_version += 1
        obj.name, obj.email, obj.username = name, email.lower(), username.lower() or None
        obj.role, obj.active, obj.modified_by = role, active, current_user.id
        if password:
            obj.set_password(password)
        db.session.flush()
        db.session.execute(delete(Access).where(Access.user_id == obj.id))
        if role != "super_admin":
            db.session.add(Access(user_id=obj.id, company_id=company_id))
        audit("Updated user" if ident else "Created user", "Users",
              company_id if role != "super_admin" else None, obj.id)
        if old_role and old_role != role:
            audit("Changed role", "Users", company_id if role != "super_admin" else None, obj.id)
        if ident and password:
            audit("Reset password", "Users", company_id if role != "super_admin" else None, obj.id)
        db.session.commit()
        flash("User saved.", "success")
        return redirect(url_for("admin.user_list"))
    return render_template("user_edit.html", title="Edit user" if ident else "Add user", obj=obj,
                           roles=roles, companies=active_companies, assigned=assigned)


@bp.get("/roles")
@require("super")
def role_list():
    from ..permissions import PERMISSIONS
    return render_template("roles.html", title="Roles and Permissions", roles=ROLES, permissions=PERMISSIONS)


@bp.get("/audit")
@require("super")
def audit_list():
    rows = db.paginate(select(Audit, User.email, Company.name)
                       .outerjoin(User, User.id == Audit.user_id)
                       .outerjoin(Company, Company.id == Audit.company_id)
                       .order_by(Audit.id.desc()), per_page=30, error_out=False)
    entries = db.session.execute(select(Audit, User.email, Company.name)
                                 .outerjoin(User, User.id == Audit.user_id)
                                 .outerjoin(Company, Company.id == Audit.company_id)
                                 .order_by(Audit.id.desc()).offset((rows.page - 1) * 30).limit(30)).all()
    return render_template("audit.html", title="Audit Logs", page=rows, entries=entries)


@bp.route("/settings", methods=["GET", "POST"])
@require("super")
def settings():
    notice = db.session.scalar(select(Setting).where(Setting.key == "announcement"))
    if request.method == "POST":
        value = request.form.get("announcement", "").strip()
        if len(value) > 500:
            abort(400, "Use at most 500 characters.")
        if not notice:
            notice = Setting(key="announcement", created_by=current_user.id)
            db.session.add(notice)
        notice.value, notice.modified_by = value, current_user.id
        audit("Updated announcement", "Settings")
        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("admin.settings"))
    return render_template("settings.html", title="Application Settings", notice=notice)

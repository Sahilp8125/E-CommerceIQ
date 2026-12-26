from functools import wraps

from flask import abort, request, session
from flask_login import current_user, login_required
from sqlalchemy import select

from .extensions import db
from .models import Access, Audit, Company

ROLES = {
    "super_admin": "Super Admin", "company_admin": "Company Admin",
    "company_analyst": "Company Analyst", "company_viewer": "Company Viewer",
}
PERMISSIONS = {
    "view": set(ROLES),
    "detail": {"super_admin", "company_admin", "company_analyst"},
    "report": {"super_admin", "company_admin", "company_analyst"},
    "write": {"super_admin", "company_admin"},
    "users": {"super_admin", "company_admin"},
    "super": {"super_admin"},
}


def allowed(permission):
    return current_user.is_authenticated and current_user.role in PERMISSIONS[permission]


def require(permission):
    def decorate(fn):
        @wraps(fn)
        @login_required
        def checked(*args, **kwargs):
            if not allowed(permission):
                abort(403)
            return fn(*args, **kwargs)
        return checked
    return decorate


def companies():
    query = select(Company).where(Company.active).order_by(Company.name)
    if not allowed("super"):
        query = query.join(Access).where(Access.user_id == current_user.id)
    return list(db.session.scalars(query))


def company_scope(ident):
    ident = str(ident or "")
    if not ident.isdecimal() or len(ident) > 9:
        abort(400, "Select a valid company.")
    query = select(Company).where(Company.id == int(ident), Company.active)
    if not allowed("super"):
        query = query.join(Access).where(Access.user_id == current_user.id)
    company = db.session.scalar(query)
    if not company:
        abort(403, "You do not have access to this company.")
    return company


def selected_company(accessible=None):
    if accessible is None:
        accessible = companies()
    ident = session.get("company_id")
    return next((c for c in accessible if c.id == ident), accessible[0] if accessible else None)


def request_company():
    ident = request.values.get("company_id")
    if ident:
        return company_scope(ident)
    company = selected_company()
    if not company:
        abort(404, "No active company is assigned to this account.")
    return company


def audit(action, module, company_id=None, record_id=None, result="Success", user_id=None):
    db.session.add(Audit(action=action, module=module, company_id=company_id,
                         record_id=str(record_id)[:120] if record_id is not None else None,
                         result=result, user_id=user_id or current_user.get_id() and current_user.id))

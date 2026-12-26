from flask import Blueprint, abort, flash, redirect, request, url_for
from flask_login import current_user
from sqlalchemy import delete, select, update

from ..extensions import db
from ..models import Access, Audit, Batch, Category, Company, ImportErrorRow, Product, Subcategory, User
from ..permissions import audit, company_scope, require
from .admin import user_query

bp = Blueprint("deletion", __name__, url_prefix="/delete")


@bp.post("/company/<int:ident>")
@require("super")
def company(ident):
    obj = db.get_or_404(Company, ident)
    if request.form.get("confirmation") != obj.code:
        abort(400, "Enter the company code to confirm permanent deletion.")
    # Preserve historical audit events without retaining a deleted company reference.
    db.session.execute(update(Audit).where(Audit.company_id == ident).values(company_id=None))
    for table in reversed(db.metadata.sorted_tables):
        if table.name != "audit_logs" and "company_id" in table.c:
            db.session.execute(delete(table).where(table.c.company_id == ident))
    name = obj.name
    db.session.delete(obj)
    audit("Permanently deleted company", "Companies", record_id=f"{ident} {name}")
    db.session.commit()
    flash("Company and its business data permanently deleted. User accounts retained.", "success")
    return redirect(url_for("admin.company_list"))


@bp.post("/user/<int:ident>")
@require("super")
def user(ident):
    obj = db.session.scalar(user_query().where(User.id == ident))
    if not obj:
        abort(404)
    if ident == current_user.id:
        abort(400, "Your signed-in account cannot be deleted.")
    if obj.role == "super_admin" and obj.active:
        another = db.session.scalar(select(User.id).where(
            User.role == "super_admin", User.active, User.id != ident).limit(1))
        if not another:
            abort(409, "Keep at least one active Super Admin.")
    db.session.execute(delete(Access).where(Access.user_id == ident))
    db.session.execute(update(Audit).where(Audit.user_id == ident).values(user_id=None))
    db.session.delete(obj)
    audit("Permanently deleted user", "Users", record_id=ident)
    db.session.commit()
    flash("User permanently deleted.", "success")
    return redirect(url_for("admin.user_list"))


@bp.post("/<kind>/<int:ident>")
@require("super")
def record(kind, ident):
    models = {"product": Product, "category": Category, "subcategory": Subcategory, "batch": Batch}
    model = models.get(kind)
    if model is None:
        abort(404)
    obj = db.get_or_404(model, ident)
    company = company_scope(obj.company_id)
    if kind == "batch":
        # Deleting history does not delete the imported business rows.
        db.session.execute(delete(ImportErrorRow).where(ImportErrorRow.batch_id == ident,
                                                       ImportErrorRow.company_id == company.id))
        for table in db.metadata.sorted_tables:
            if "batch_id" in table.c and table.name != "import_errors":
                db.session.execute(update(table).where(table.c.batch_id == ident,
                    table.c.company_id == company.id).values(batch_id=None))
    else:
        for table in db.metadata.sorted_tables:
            for fk in table.foreign_keys:
                if fk.column.table.name == model.__tablename__:
                    if db.session.scalar(select(table.c.id).where(fk.parent == ident).limit(1)):
                        abort(409, "This record is used by other records. Remove or reassign those links before permanent deletion.")
    db.session.delete(obj)
    audit("Permanently deleted " + kind, "Data management", company.id, ident)
    db.session.commit()
    flash("Permanently deleted. " + ("Imported business records retained." if kind == "batch" else ""), "success")
    endpoint = {"product": "records.index", "category": "records.categories",
                "subcategory": "records.categories", "batch": "uploads.history"}[kind]
    args = {"company_id": company.id}
    if kind == "product":
        args["kind"] = "products"
    return redirect(url_for(endpoint, **args))

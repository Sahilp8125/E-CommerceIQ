import io
import json
import re
import time
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, abort, current_app, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from openpyxl import Workbook
from sqlalchemy import select
from werkzeug.utils import secure_filename

from ..extensions import db
from ..models import Batch, ImportErrorRow
from ..permissions import audit, company_scope, request_company, require
from ..services.cleaning import FIELDS, KINDS, REQUIRED, InputError, auto_mapping, digest, load_table, validate
from ..services.importing import MODES, existing_keys, import_rows
from ..services.reporting import download

bp = Blueprint("uploads", __name__, url_prefix="/data")
EXAMPLES = {
    "sales": {"order_id": "SO-1001", "line_id": "1", "order_date": "2025-03-15",
              "product_id": "SKU-001", "product_name": "Desk lamp", "quantity": 2, "sales": 120, "profit": 30},
    "products": {"product_id": "SKU-001", "product_name": "Desk lamp", "category": "Lighting"},
    "purchases": {"purchase_id": "PO-1001", "line_id": "1", "purchase_date": "2025-03-01",
                  "product_id": "SKU-001", "quantity": 20, "unit_cost": 30, "amount": 600},
    "returns": {"return_id": "RT-1001", "order_id": "SO-1001", "return_date": "2025-03-18",
                "product_id": "SKU-001", "quantity": 1, "refund": 60},
    "inventory": {"product_id": "SKU-001", "snapshot_date": "2025-03-31", "opening": 10,
                  "purchased": 20, "sold": 2, "returned": 1, "adjustment": 0, "reorder_level": 5, "unit_cost": 30},
}


def stage_dir():
    path = Path(current_app.instance_path) / "staged"
    path.mkdir(exist_ok=True)
    return path


def stage_info(token):
    if not re.fullmatch("[a-f0-9]{32}", token):
        abort(404)
    folder = stage_dir()
    metadata = folder / (token + ".json")
    try:
        info = json.loads(metadata.read_text(encoding="utf-8"))
    except FileNotFoundError:
        abort(404, "This staged upload has expired. Upload the file again.")
    if info["actor"] != current_user.id:
        abort(403)
    if time.time() - info["created"] > 86400:
        abort(404, "This staged upload has expired. Upload the file again.")
    company = company_scope(info["company_id"])
    return metadata, folder / (token + info["suffix"]), info, company


@bp.route("/import", methods=["GET", "POST"])
@require("write")
def start():
    company = request_company()
    if request.method == "GET":
        return render_template("upload.html", title="Upload Data", kinds=KINDS, company=company)
    kind = request.form.get("kind")
    if kind not in KINDS:
        abort(400, "Select a dataset type.")
    upload = request.files.get("file")
    filename = secure_filename(upload.filename or "") if upload else ""
    suffix = Path(filename).suffix.lower()
    if suffix not in {".xlsx", ".csv"}:
        abort(400, "Upload an XLSX or CSV file.")
    folder = stage_dir()
    for candidate in folder.iterdir():
        if candidate.is_file() and re.fullmatch("[a-f0-9]{32}\\.(json|csv|xlsx)", candidate.name):
            try:
                if time.time() - candidate.stat().st_mtime > 86400:
                    candidate.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
    token = uuid4().hex
    file = folder / (token + suffix)
    upload.save(file)
    try:
        load_table(file, preview=True)
    except InputError as exc:
        file.unlink(missing_ok=True)
        abort(400, str(exc))
    info = dict(actor=current_user.id, company_id=company.id, kind=kind, filename=filename[:255],
                suffix=suffix, created=time.time(), file_hash=digest(file.read_bytes()),
                size=file.stat().st_size, sample="sample" in request.form)
    (folder / (token + ".json")).write_text(json.dumps(info), encoding="utf-8")
    audit("Staged file", "Imports", company.id, token)
    db.session.commit()
    target = url_for("uploads.review", token=token)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return {"location": target}
    return redirect(target)


@bp.route("/import/<token>", methods=["GET", "POST"])
@require("write")
def review(token):
    metadata, path, info, company = stage_info(token)
    kind = info["kind"]
    sheet = request.values.get("sheet") or None
    mode = request.form.get("mode", "skip")
    phase = request.form.get("phase", "map")
    if mode not in MODES or phase not in {"map", "validate", "confirm", "errors"}:
        abort(400)
    metrics, errors, error = None, [], None
    try:
        sheets, sheet, preview = load_table(path, sheet, preview=True)
    except InputError as exc:
        abort(400, str(exc))
    headers = list(preview.columns)
    mapping = auto_mapping(headers, kind)
    rows = []
    if request.method == "POST" and phase != "map":
        mapping = {target: request.form.get("map_" + target) for target in FIELDS[kind]
                   if request.form.get("map_" + target)}
        try:
            _, _, frame = load_table(path, sheet)
            rows, errors, metrics = validate(frame, kind, mapping)
            if phase == "errors":
                keys = ["row_number", "field", "original", "message", "correction"]
                return download("csv", "validation-errors",
                    ["Source row", "Column", "Original value", "Validation error", "Suggested correction"],
                    ([error[key] for key in keys] for error in errors))
            existing = existing_keys(kind, company.id)
            metrics["existing"] = sum(key in existing for key, _ in rows)
            if phase == "confirm":
                if digest(path.read_bytes()) != info["file_hash"]:
                    raise InputError("The staged file changed. Upload the file again.")
                batch = import_rows(company.id, kind, rows, errors, metrics, filename=info["filename"],
                                    file_hash=info["file_hash"], worksheet=sheet, mode=mode,
                                    actor=current_user.id, sample=info["sample"], mapping=mapping,
                                    confirmed=request.form.get("confirm_replace") == "yes")
                audit("Imported dataset", "Imports", company.id, batch.id)
                db.session.commit()
                metadata.unlink(missing_ok=True)
                path.unlink(missing_ok=True)
                return redirect(url_for("uploads.batch_details", ident=batch.id))
        except InputError as exc:
            db.session.rollback()
            error = str(exc)
    show_rows = [[str(value) if value is not None else "" for value in row]
                 for row in preview.itertuples(index=False, name=None)]
    return render_template("import_review.html", title="Review import", token=token, company=company,
                           info=info, sheets=sheets, sheet=sheet, headers=headers, rows=show_rows,
                           kind_label=KINDS[kind], fields=FIELDS[kind], required=REQUIRED[kind],
                           mapping=mapping, modes=MODES, mode=mode, metrics=metrics,
                           errors=errors[:25], error=error), 400 if error else 200


@bp.get("/imports")
@require("write")
def history():
    company = request_company()
    page = max(1, request.args.get("page", 1, type=int))
    batches = db.paginate(select(Batch).where(Batch.company_id == company.id)
                         .order_by(Batch.id.desc()), page=page, per_page=25, error_out=False)
    return render_template("history.html", title="Imports & Data Quality",
                           batches=batches, company=company, kinds=KINDS)


def scoped_batch(ident):
    batch = db.session.get(Batch, ident)
    if not batch:
        abort(404)
    company = company_scope(batch.company_id)
    return batch, company


@bp.get("/imports/<int:ident>")
@require("write")
def batch_details(ident):
    batch, company = scoped_batch(ident)
    return render_template("batch.html", title="Import results", batch=batch, company=company,
                           kind=KINDS[batch.kind])


@bp.get("/imports/<int:ident>/errors.csv")
@require("write")
def errors_download(ident):
    batch, company = scoped_batch(ident)
    query = select(ImportErrorRow.row_number, ImportErrorRow.field, ImportErrorRow.original,
                   ImportErrorRow.message, ImportErrorRow.correction).where(
                       ImportErrorRow.company_id == company.id, ImportErrorRow.batch_id == batch.id
                   ).order_by(ImportErrorRow.row_number, ImportErrorRow.id)
    return download("csv", f"validation-{ident}", ["Source row", "Column", "Original value",
                    "Validation error", "Suggested correction"], db.session.execute(query))


@bp.get("/templates/<kind>.xlsx")
@require("write")
def template(kind):
    if kind not in KINDS:
        abort(404)
    book = Workbook()
    sheet = book.active
    sheet.title = "Cleaned_data" if kind == "sales" else KINDS[kind]
    sheet.append(FIELDS[kind])
    sheet.append([EXAMPLES[kind].get(field) for field in FIELDS[kind]])
    sheet.freeze_panes = "A2"
    stream = io.BytesIO()
    book.save(stream)
    stream.seek(0)
    return send_file(stream, as_attachment=True, download_name=f"commerceiq-{kind}-template.xlsx")

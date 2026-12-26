import io
import os
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.extensions import db
from app.models import Access, Audit, Batch, Company, Product, Sale, User
from app.services.cleaning import FIELDS, InputError, auto_mapping, digest, load_table, validate
from app.services.importing import import_rows
from conftest import login

HEADERS = "Order ID,Order Line ID,Order Date,Product ID,Item Name,Category,Region,Units Sold,Revenue,Net Profit,Shipping Cost,Order Status,Customer Name,Discount\n"
VALID = [
    "O-1,1,2025-01-10,P-1,Desk Lamp,Home,East,2,100,25,8,Delivered,A. Demo,10%",
    "O-1,2,2025-01-10,P-2,Power Cable,Tech,East,1,50,-5,3,Delivered,A. Demo,20%",
    "O-2,1,2025-02-10,P-1,Desk Lamp,Home,West,3,200,40,10,Delivered,B. Demo,0",
    "O-3,1,2025-02-15,P-2,Power Cable,Tech,West,1,600,400,3,Cancelled,C. Demo,0",
]


def csv_content(rows):
    return (HEADERS + "\n".join(rows) + "\n").encode()


def stage(client, content, kind="sales", filename="demo.csv", cid=1):
    response = client.post("/data/import", data={"file": (io.BytesIO(content), filename),
                           "company_id": cid, "kind": kind}, content_type="multipart/form-data")
    return response


def mapped(content=HEADERS, phase="confirm", mode="skip", sheet=None):
    if isinstance(content, str):
        headers = content.rstrip().split(",")
    else:
        headers = content
    mapping = {"map_" + key: source for key, source in auto_mapping(headers, "sales").items()}
    mapping.update(phase=phase, mode=mode)
    if sheet:
        mapping["sheet"] = sheet
    return mapping


def import_csv(client, rows=VALID, cid=1, mode="skip"):
    start = stage(client, csv_content(rows), cid=cid)
    assert start.status_code == 302, start.get_data(as_text=True)
    return client.post(start.location, data=mapped(mode=mode))


@pytest.fixture()
def populated(client):
    assert login(client).status_code == 302
    assert import_csv(client).status_code == 302
    return client


@pytest.mark.parametrize("user,secret,status", [
    ("admin", None, 302), ("nobody", None, 401), ("analyst", "wrong", 401), ("inactive", None, 401),
])
def test_login(client, user, secret, status):
    response = login(client, user, secret) if secret is not None else login(client, user)
    assert response.status_code == status


def test_login_rate_limit(client):
    for _ in range(8):
        assert login(client, "analyst", "wrong").status_code == 401
    assert login(client, "analyst", "wrong").status_code == 429


def test_csrf(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    assert login(client).status_code == 400
    assert client.get("/login").status_code == 200


def test_unauthorized_api(client):
    assert client.get("/api/analytics/executive").status_code == 401


def test_project_accounts_have_distinct_logins_and_rotate_hashes(app):
    from app.commands import PROJECT_EMAILS, project_accounts
    initial = "Demo-fixture-password-741"
    rotated = "Demo-fixture-password-852"
    with app.app_context():
        project_accounts(1, initial)
        project_accounts(1, rotated)
        accounts = list(db.session.scalars(select(User).where(User.email.in_(PROJECT_EMAILS.values()))))
        assert len(accounts) == 4
        for user in accounts:
            assert PROJECT_EMAILS[user.role] == user.email
            assert user.verify(rotated) and not user.verify(initial)
            assert bool(db.session.get(Access, (user.id, 1))) == (user.role != "super_admin")


def test_role_permissions(app):
    manager = app.test_client()
    assert login(manager, "manager").status_code == 302
    assert manager.get("/data/import").status_code == 200
    assert manager.get("/admin/users").status_code == 200
    assert manager.get("/admin/companies").status_code == 403
    analyst = app.test_client()
    assert login(analyst, "analyst").status_code == 302
    assert analyst.get("/reports").status_code == 200
    assert analyst.get("/records/sales").status_code == 200
    assert analyst.get("/data/import").status_code == 403
    assert analyst.post("/records/sales/1/delete", data={"company_id": 1}).status_code == 403
    assert analyst.get("/api/comparison").status_code == 403
    viewer = app.test_client()
    assert login(viewer, "viewer").status_code == 302
    assert viewer.get("/api/analytics/executive").status_code == 200
    assert viewer.get("/api/analytics/customers").status_code == 403
    assert viewer.get("/reports").status_code == 403


def test_final_project_labels(populated, app):
    from app.models import Company
    with app.app_context():
        db.session.get(Company, 1).sample = True
        for batch in db.session.scalars(select(Batch).where(Batch.company_id == 1)):
            batch.sample = True
        db.session.commit()
    for route in ('/', '/analytics/sales', '/admin/companies', '/admin/companies/1',
                  '/admin/companies/1/edit', '/data/import', '/data/imports',
                  '/records/sales', '/reports', '/reports/download/executive.print'):
        response = populated.get(route)
        assert response.status_code == 200, route
        text = response.get_data(as_text=True).lower()
        assert 'demonstration' not in text and '>demo<' not in text and 'local demo' not in text, route
    populated.post('/logout')
    assert 'local demo' not in populated.get('/login').get_data(as_text=True).lower()
    command = app.test_cli_runner().invoke(args=['seed-project', '--help'])
    assert command.exit_code == 0
    assert 'demo' not in command.output.lower()


def test_company_isolation(app, populated):
    assert import_csv(populated, cid=2).status_code == 302
    with app.app_context():
        line = db.session.scalar(select(Sale.id).where(Sale.company_id == 2))
        batch = db.session.scalar(select(Batch.id).where(Batch.company_id == 2))
    analyst = app.test_client()
    assert login(analyst, "analyst").status_code == 302
    for route in ("/api/analytics/executive?company_id=2", "/reports/records/sales.csv?company_id=2",
                  f"/records/sales/{line}?company_id=2"):
        assert analyst.get(route).status_code == 403
    assert analyst.get(f"/records/sales/{line}?company_id=1").status_code == 404
    manager = app.test_client()
    assert login(manager, "manager").status_code == 302
    assert manager.get(f"/data/imports/{batch}/errors.csv").status_code == 403
    assert stage(manager, csv_content(VALID), cid=2).status_code == 403


def test_company_and_user_creation(app, client):
    assert login(client).status_code == 302
    assert client.post("/admin/companies/new", data={
        "name": "New Retail", "code": "retail", "currency": "GBP", "active": "on"
    }).status_code == 302
    with app.app_context():
        company = db.session.scalar(select(Company).where(Company.code == "RETAIL"))
        cid = company.id
    assert client.post("/admin/users/new", data={
        "name": "New User", "email": "new@test.example", "username": "newuser",
        "role": "company_analyst", "company_id": cid, "password": "Secure-test-password",
        "active": "on"
    }).status_code == 302
    with app.app_context():
        user = db.session.scalar(select(User).where(User.username == "newuser"))
        assert user.verify("Secure-test-password")
        assert db.session.get(Access, (user.id, cid))
    manager = app.test_client()
    assert login(manager, "manager").status_code == 302
    assert manager.post("/admin/users/new", data={
        "name": "Escalation", "email": "escalation@test.example", "role": "super_admin",
        "active": "on", "password": "Secure-test-password", "company_id": 1
    }).status_code == 400


def test_csv_validation_duplicates_and_multiline_order(app, client):
    assert login(client).status_code == 302
    malformed = "O-BAD,1,2025-01-10,P-4,Invalid,Home,East,-2,12,4,1,Delivered,Local,9"
    rows = VALID + [VALID[0], malformed]
    start = stage(client, csv_content(rows))
    assert start.status_code == 302
    review = client.post(start.location, data=mapped(phase="validate"))
    assert review.status_code == 200
    assert b"Validation summary" in review.data
    assert b"whole number" in review.data
    outcome = client.post(start.location, data=mapped())
    assert outcome.status_code == 302
    assert import_csv(client, rows).status_code == 400
    with app.app_context():
        batch = db.session.scalar(select(Batch))
        assert batch.metrics["total"] == 6
        assert batch.metrics["duplicates"] == 1
        assert batch.metrics["invalid"] == 1
        assert batch.metrics["imported"] == 4
        assert db.session.scalar(select(func.count(Sale.id))) == 4
        assert db.session.scalar(select(func.count(func.distinct(Sale.order_id)))) == 3
        ident = batch.id
    response = client.get(f"/data/imports/{ident}/errors.csv")
    assert b"quantity" in response.data and b"Suggested correction" in response.data


def test_invalid_file_and_missing_columns(client):
    assert login(client).status_code == 302
    assert stage(client, b"<html>", filename="demo.html").status_code == 400
    assert stage(client, b"not a workbook", filename="demo.xlsx").status_code == 400
    start = stage(client, b"Order ID,Sales\nO-1,50\n")
    assert start.status_code == 302
    result = client.post(start.location, data=mapped("Order ID,Sales", phase="validate"))
    assert result.status_code == 400
    assert b"Map required columns" in result.data


def workbook_example():
    workbook = Workbook()
    workbook.active.title = "KPI"
    workbook.active.append(["irrelevant"])
    data = workbook.create_sheet("Cleaned_data")
    headers = ["order_id", "order_date", "ship_date", "ship_mode", "Customer name", "segment",
               "state", "country", "market", "region", "product_id", "category", "sub_category",
               "product_name", "sales", "quantity", "discount", "profit", "shipping_cost",
               "order_priority", "year"]
    data.append(headers)
    data.append(["EX-1", "2025-04-10", "2025-04-13", "Standard", "Test shopper", "Consumer",
                 "California", "United States", "US", "West", "EX-P", "Office", "Lighting",
                 "Example lamp", 120, 2, .15, 21, 8, "High", 2025])
    workbook.create_sheet("Pivot tables")
    workbook.create_sheet("Dashboard")
    out = io.BytesIO()
    workbook.save(out)
    return headers, out.getvalue()


def test_excel_original_layout(client):
    assert login(client).status_code == 302
    headers, content = workbook_example()
    start = stage(client, content, filename="workbook.xlsx")
    assert start.status_code == 302
    review = client.get(start.location)
    assert b'Cleaned_data' in review.data
    assert b'>Pivot tables<' not in review.data
    result = client.post(start.location, data=mapped(headers, sheet="Cleaned_data"))
    assert result.status_code == 302
    metrics = client.get("/api/analytics/executive?company_id=1").json["metrics"]
    assert metrics["sales"] == 120
    assert metrics["profit"] == 21
    assert metrics["cogs"] is None
    assert metrics["cancelled"] is None


def test_supplied_workbook(app):
    source = Path(os.getenv("COMMERCEIQ_REFERENCE_XLSX",
                          "reference_documents/ECommerce_Data_Analysis.xlsx"))
    if not source.is_file():
        pytest.skip("The original ECommerce_Data_Analysis.xlsx was not supplied.")
    command = app.test_cli_runner().invoke(args=["import-file", "ALPHA", "sales", str(source),
                                                "--sheet", "Cleaned_data"])
    assert command.exit_code == 0, command.output
    with app.app_context():
        assert db.session.scalar(select(func.count(Sale.id))) >= 50000


def test_update_and_replace_guards(app, populated):
    changed = VALID[0].replace(",100,25,", ",130,55,")
    assert import_csv(populated, [changed], mode="append").status_code == 400
    assert import_csv(populated, [changed], mode="update").status_code == 302
    assert import_csv(populated, [VALID[1]], mode="replace").status_code == 400
    with app.app_context():
        assert db.session.scalar(select(func.count(Sale.id))) == 4
        assert db.session.scalar(select(Sale.sales).where(Sale.line_code == "1").order_by(Sale.id)) == 130
    start = stage(populated, csv_content([VALID[1]]))
    result = populated.post(start.location, data=dict(mapped(mode="replace"), confirm_replace="yes"))
    assert result.status_code == 302
    with app.app_context():
        assert db.session.scalar(select(func.count(Sale.id))) == 1


def test_database_failure_rolls_back_replacement(app, populated, monkeypatch):
    import app.services.importing as importing
    real = importing.line_payload

    def explode(*args, **kwargs):
        raise RuntimeError("Forced failure after batch and replacement delete")

    monkeypatch.setattr(importing, "line_payload", explode)
    frame = pd.DataFrame([dict(order_id="ROLLBACK", order_date="2025-01-02",
                               product_id="OTHER", quantity=1, sales=25)])
    rows, errors, counts = validate(frame, "sales", {key: key for key in frame.columns})
    with app.app_context():
        with pytest.raises(RuntimeError):
            import_rows(1, "sales", rows, errors, counts, filename="rollback.csv",
                        file_hash=digest(b"rollback"), mode="replace", confirmed=True)
        db.session.rollback()
        assert db.session.scalar(select(func.count(Sale.id))) == 4
        assert db.session.scalar(select(func.count(Batch.id))) == 1
        assert db.session.scalar(select(Product.id).where(Product.code == "OTHER")) is None
    monkeypatch.setattr(importing, "line_payload", real)


def test_transaction_crud(app, client):
    assert login(client, "manager").status_code == 302
    form = dict(company_id=1, order_id="SO1", order_date="2025-03-01", product_id="P1", quantity=2,
                sales=60, profit=-7, product_name="Fixture product")
    response = client.post("/records/sales/new", data=form)
    assert response.status_code == 302, response.get_data(as_text=True)
    detail = client.get(response.location)
    assert detail.status_code == 200 and b"Fixture product" in detail.data
    with app.app_context():
        ident = db.session.scalar(select(Sale.id))
    assert client.post(f"/records/sales/{ident}/edit", data=dict(form, sales=80)).status_code == 302
    assert client.get("/api/analytics/executive").json["metrics"]["sales"] == 80
    assert client.post(f"/records/sales/{ident}/delete", data={"company_id": 1}).status_code == 403
    client.post('/logout')
    assert login(client, 'admin').status_code == 302
    assert client.post(f"/records/sales/{ident}/delete", data={"company_id": 1}).status_code == 302
    assert client.get("/api/analytics/executive").json["metrics"]["orders"] == 0


def test_kpis_filters_and_missing_cost(populated):
    result = populated.get("/api/analytics/executive?company_id=1").json["metrics"]
    assert result["sales"] == 350
    assert result["orders"] == 3
    assert result["recognized_orders"] == 2
    assert result["units"] == 6
    assert result["profit"] == 60
    assert result["positive"] == 65
    assert result["loss"] == 5
    assert result["margin"] == pytest.approx(60 / 350 * 100)
    assert result["aov"] == 175
    assert result["discount"] == pytest.approx(7.5)
    assert result["shipping"] == 21
    assert result["delivered"] == 2
    assert result["cancelled"] == 1
    assert result["cogs"] is None and result["purchases"] is None
    for query in ("from=2025-01-01&to=2025-01-31", "year=2025&month=1",
                  "region=East", "status=Delivered&region=East", "fy=2024&month=1"):
        assert populated.get("/api/analytics/sales?" + query).json["metrics"]["sales"] == 150
    assert populated.get("/api/analytics/orders?from=2025-04-02&to=2025-04-01").status_code == 400
    assert populated.get("/api/analytics/sales?grain=invalid").status_code == 400


def test_zero_and_calculated_profit(client):
    assert login(client).status_code == 302
    first = dict(order_id="O-0", order_date="2025-04-01", product_id="ZERO", quantity=1, sales=0)
    assert client.post("/records/sales/new", data=first).status_code == 302
    assert client.get("/api/analytics/profit").json["metrics"]["margin"] is None
    second = dict(order_id="O-1", order_date="2025-04-01", product_id="FULL", quantity=2, sales=100,
                  unit_cost=30, shipping_cost=5, other_expenses=2)
    assert client.post("/records/sales/new", data=second).status_code == 302
    metrics = client.get("/api/analytics/profit").json["metrics"]
    assert metrics["profit"] == 33
    assert metrics["profit_lines"] == 1 and metrics["reported_lines"] == 0
    assert metrics["margin"] is None
    complete = client.get("/api/analytics/profit?product=FULL").json["metrics"]
    assert complete["gross"] == 40 and complete["margin"] == 33


def test_every_dashboard_filter_and_grain(client):
    assert login(client, "manager").status_code == 302
    form = dict(company_id=1, order_id="FILTER-1", order_date="2025-05-12", ship_date="2025-05-14",
                product_id="FILTER-P", product_name="Filter fixture", quantity=1, sales=25, profit=7,
                category="Home Goods", subcategory="Desk", region="West", country="India",
                city="Pune", state="Maharashtra", market="APAC", segment="Consumer",
                customer_id="FILTER-C", ship_mode="Standard Class", payment="UPI", status="Delivered",
                priority="High")
    assert client.post("/records/sales/new", data=form).status_code == 302
    dates = {"year": 2025, "month": 5, "quarter": 2, "fy": 2025,
             "from": "2025-05-12", "to": "2025-05-12"}
    dimensions = {key: form[key] for key in ("category", "subcategory", "region", "country", "city",
        "state", "market", "segment", "ship_mode", "payment", "status", "priority")}
    dimensions["product"] = "FILTER-P"
    for key, value in (dates | dimensions).items():
        result = client.get("/api/analytics/sales", query_string={"company_id": 1, key: value})
        assert result.status_code == 200, (key, value, result.json)
        assert result.json["metrics"]["sales"] == 25
    for grain in ("day", "week", "month", "quarter", "year"):
        result = client.get("/api/analytics/sales", query_string=dates | dimensions | {"grain": grain})
        assert result.status_code == 200 and result.json["charts"][0]["series"][0]["values"] == [25]
    assert client.get("/api/analytics/executive?category=Unrelated").json["metrics"]["sales"] is None


def test_catalog_product_detail_and_inventory(client):
    assert login(client, "manager").status_code == 302
    assert client.post("/records/categories", data={
        "company_id": 1, "kind": "category", "name": "Lighting"
    }).status_code == 302
    product = client.post("/records/products/new", data={
        "company_id": 1, "product_id": "LAMP", "product_name": "Desk lamp", "category": "Lighting"
    })
    assert product.status_code == 302
    assert b"Product performance" in client.get(product.location).data
    assert client.post("/records/purchases/new", data={
        "company_id": 1, "purchase_id": "PO1", "purchase_date": "2025-08-01",
        "product_id": "LAMP", "quantity": 2, "unit_cost": 30, "charges": 1
    }).status_code == 302
    assert client.get("/api/analytics/purchases").json["metrics"]["purchases"] == 61
    assert client.post("/records/inventory/new", data={
        "company_id": 1, "product_id": "LAMP", "snapshot_date": "2025-08-10",
        "opening": 1, "purchased": 2, "sold": 2, "returned": 0, "adjustment": 0, "reorder_level": 2
    }).status_code == 302
    assert b"Low stock" in client.get("/records/inventory?stock=Low+stock").data


def test_company_comparison_and_reports(populated):
    assert import_csv(populated, [VALID[2]], cid=2).status_code == 302
    result = populated.get("/api/comparison?companies=1&companies=2").json["companies"]
    assert [row["currency"] for row in result] == ["USD", "INR"]
    assert [row["sales"] for row in result] == [350, 200]
    assert populated.get("/api/comparison?companies=1").status_code == 400
    xlsx = populated.get("/reports/download/monthly.xlsx?company_id=1&month=1")
    assert xlsx.data.startswith(b"PK")
    ws = load_workbook(io.BytesIO(xlsx.data), read_only=True).active
    rows = list(ws.values)
    assert rows[1][0:2] == ("2025-01", 150)
    pdf = populated.get("/reports/download/monthly.pdf?company_id=1")
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF")
    csv = populated.get("/reports/records/sales.csv?company_id=1&region=East")
    assert csv.status_code == 200
    assert b"Desk Lamp" in csv.data and b"O-2" not in csv.data


@pytest.mark.parametrize("path", [
    "/", "/analytics/sales", "/analytics/profit", "/analytics/purchases", "/analytics/products",
    "/analytics/insights", "/comparison", "/admin/companies", "/admin/companies/1",
    "/admin/users", "/admin/roles", "/admin/audit", "/admin/settings", "/data/import",
    "/data/imports", "/records/sales", "/records/purchases", "/records/products",
    "/records/inventory", "/records/returns", "/reports", "/reports?tab=export",
])
def test_pages_render(populated, path):
    result = populated.get(path)
    assert result.status_code == 200, result.get_data(as_text=True)

import sqlite3

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import User
from conftest import login


@pytest.mark.parametrize("kind,form,field,value", [
    ("sales", dict(order_id="CHECK-1", order_date="2026-01-10", product_id="P1",
                   product_name="Test product", quantity=2, sales=100, profit=20), "sales", "120"),
    ("purchases", dict(purchase_id="PC-1", purchase_date="2026-01-10", product_id="P1",
                       product_name="Test product", quantity=4, unit_cost=20), "amount", "95"),
    ("products", dict(product_id="P1", product_name="Test product", category="Home",
                      subcategory="Lighting"), "product_name", "Updated product"),
    ("returns", dict(return_id="RT-1", order_id="CHECK-1", return_date="2026-01-12",
                     product_id="P1", quantity=1, refund=50), "refund", "45"),
    ("inventory", dict(product_id="P1", snapshot_date="2026-01-12", opening=10,
                       purchased=4, sold=2, returned=0, adjustment=0, reorder_level=3), "opening", "15"),
])
def test_add_edit_and_remove_all_record_types(client, kind, form, field, value):
    assert login(client).status_code == 302
    assert client.get(f"/records/{kind}/new?company_id=1").status_code == 200
    created = client.post(f"/records/{kind}/new", data=dict(form, company_id=1))
    assert created.status_code == 302, created.get_data(as_text=True)
    detail = created.location
    assert client.get(detail).status_code == 200
    edit = detail.split("?")[0] + "/edit?company_id=1"
    assert client.get(edit).status_code == 200
    changed = client.post(edit, data=dict(form | {field: value}, company_id=1))
    assert changed.status_code == 302, changed.get_data(as_text=True)
    assert client.get(changed.location).status_code == 200
    assert client.post(detail.split("?")[0] + "/delete?company_id=1").status_code == 302


def test_administration_forms_and_updates(app, client):
    assert login(client).status_code == 302
    for path in ("/admin/companies/new", "/admin/companies/1/edit", "/admin/users/new",
                 "/admin/users/3/edit", "/records/categories", "/admin/settings", "/account"):
        assert client.get(path).status_code == 200, path
    assert client.post("/admin/companies/1/edit", data=dict(name="Updated Alpha", code="ALPHA",
                       currency="INR", active="on")).status_code == 302
    assert client.post("/admin/users/3/edit", data=dict(name="Updated Analyst", email="analyst@test.example",
                       username="analyst", role="company_analyst", company_id=1, active="on")).status_code == 302
    assert client.post("/admin/settings", data={"announcement": "Action check"}).status_code == 302
    assert client.post("/account", data={"name": "Updated Admin"}).status_code == 302
    with app.app_context():
        assert db.session.get(User, 1).name == "Updated Admin"


def test_locked_database_returns_actionable_response(app, client):
    assert login(client).status_code == 302
    with app.app_context():
        path = db.engine.url.database
        with db.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA busy_timeout=1")
    other = sqlite3.connect(path)
    try:
        other.execute("BEGIN IMMEDIATE")
        response = client.post("/records/sales/new", data=dict(company_id=1, order_id="LOCKED",
                               order_date="2026-01-10", product_id="P1", quantity=1, sales=50))
        assert response.status_code == 503
        assert b"Write Changes" in response.data
    finally:
        other.rollback()
        other.close()

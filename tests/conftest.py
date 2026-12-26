from pathlib import Path

import pytest

from app import create_app
from app.commands import initialize_roles
from app.extensions import db
from app.models import Access, Company, User

PASSWORD = "Local-test-password-42"


@pytest.fixture()
def app(tmp_path):
    uri = "sqlite:///" + (tmp_path / "test.db").as_posix()
    app = create_app({"TESTING": True, "SECRET_KEY": "test-only-secret",
                      "SQLALCHEMY_DATABASE_URI": uri, "WTF_CSRF_ENABLED": False})
    with app.app_context():
        db.create_all()
        initialize_roles()
        db.session.add_all([Company(name="Test Alpha", code="ALPHA", currency="USD"),
                            Company(name="Test Beta", code="BETA", currency="INR")])
        db.session.flush()
        for name, role, company, active in [
            ("admin", "super_admin", None, True), ("manager", "company_admin", 1, True),
            ("analyst", "company_analyst", 1, True), ("viewer", "company_viewer", 1, True),
            ("inactive", "company_viewer", 1, False), ("other", "company_admin", 2, True)
        ]:
            user = User(name=name.title(), email=f"{name}@test.example", username=name,
                        role=role, active=active)
            user.set_password(PASSWORD)
            db.session.add(user)
            db.session.flush()
            if company:
                db.session.add(Access(user_id=user.id, company_id=company))
        db.session.commit()
    yield app


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, user="admin", password=PASSWORD):
    return client.post("/login", data={"identifier": user, "password": password})

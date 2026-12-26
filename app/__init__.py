import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, render_template, request
from flask_login import current_user
from sqlalchemy import event, make_url
from sqlalchemy.exc import IntegrityError, OperationalError

from .extensions import csrf, db, login, migrate


def create_app(config=None):
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if raw_url == "your_postgresql_connection_string":
        raw_url = ""
    raw_url = (config or {}).get("SQLALCHEMY_DATABASE_URI") or raw_url or "sqlite:///commerceiq.db"
    url = make_url(raw_url)
    local = url.get_backend_name() == "sqlite"
    if not local and url.get_backend_name() not in {"postgres", "postgresql"}:
        raise RuntimeError("Configure SQLite or a PostgreSQL connection URL.")
    if not local:
        url = url.set(drivername="postgresql+psycopg")
        if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            url = url.update_query_dict({"sslmode": "require"})
    secret = os.getenv("SECRET_KEY")
    if secret == "your_secure_random_secret":
        secret = None
    if not secret and not local and not (config or {}).get("SECRET_KEY"):
        raise RuntimeError("Set SECRET_KEY before connecting to PostgreSQL.")
    if not secret and local and not (config or {}).get("SECRET_KEY"):
        path = Path(app.instance_path) / "session.key"
        try:
            with path.open("x", encoding="ascii") as handle:
                handle.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        secret = path.read_text(encoding="ascii").strip()
    secure = os.getenv("COOKIE_SECURE", "0") == "1"
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=url, SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        SECRET_KEY=secret, MAX_CONTENT_LENGTH=int(os.getenv("MAX_UPLOAD_SIZE_MB", "50")) * 1024**2,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=secure,
        REMEMBER_COOKIE_HTTPONLY=True, REMEMBER_COOKIE_SAMESITE="Lax", REMEMBER_COOKIE_SECURE=secure,
        REMEMBER_COOKIE_DURATION=timedelta(days=14), LOCAL_DATABASE=local,
        APP_NAME=os.getenv("APP_NAME", "E-CommereceIQ"), MAX_FORM_PARTS=300,
        TEMPLATES_AUTO_RELOAD=local,
    )
    app.config.update(config or {})
    @app.template_filter("money")
    def money(value, currency):
        if value is None:
            return "N/A"
        if currency != "INR":
            return f"{currency} {value:,.2f}"
        whole, fraction = f"{abs(value):.2f}".split(".")
        groups = [whole[-3:]]
        prefix = whole[:-3]
        while prefix:
            groups.insert(0, prefix[-2:])
            prefix = prefix[:-2]
        sign = "-" if value < 0 else ""
        return f"{sign}₹{','.join(groups)}.{fraction}"

    db.init_app(app)
    csrf.init_app(app)
    login.init_app(app)
    login.login_view = "auth.sign_in"
    login.session_protection = "strong"
    from . import models
    migrate.init_app(app, db, compare_type=True, render_as_batch=local)
    if local:
        with app.app_context():
            @event.listens_for(db.engine, "connect")
            def sqlite_pragmas(connection, _):
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA busy_timeout=10000")
                cursor.close()

    @login.user_loader
    def user_loader(token):
        try:
            ident, version = map(int, token.split(":"))
        except (AttributeError, ValueError):
            return None
        user = db.session.get(models.User, ident)
        return user if user and user.active and user.session_version == version else None

    @login.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return {"error": "Sign in to continue."}, 401
        from flask import redirect, url_for
        return redirect(url_for("auth.sign_in"))

    from .routes import admin, auth, dashboard, uploads, records, reports, deletion
    for module in (auth, dashboard, admin, uploads, records, reports, deletion):
        app.register_blueprint(module.bp)
    from .commands import register
    register(app)

    from .permissions import allowed, companies, selected_company
    @app.context_processor
    def shared():
        accessible = companies() if current_user.is_authenticated else []
        notice = db.session.scalar(db.select(models.Setting.value).where(
            models.Setting.key == "announcement")) if current_user.is_authenticated else None
        return dict(can=allowed, accessible=accessible, announcement=notice,
                    organization=selected_company(accessible) if accessible else None)

    @app.after_request
    def headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if response.mimetype in {"application/json", "text/html"}:
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    def display_error(code, message):
        db.session.rollback()
        if request.path.startswith("/api/") or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return {"error": message}, code
        return render_template("error.html", code=code, message=message), code

    @app.errorhandler(IntegrityError)
    def conflict(err):
        return display_error(409, "The change conflicts with an existing record. Review the values and try again.")

    @app.errorhandler(OperationalError)
    def database_failure(err):
        if db.engine.dialect.name == "sqlite" and "locked" in str(err.orig).lower():
            return display_error(503, "Another database connection is holding a write lock. "
                                 "In DB Browser, save your intended edits with Write Changes and close "
                                 "the database tab, then retry this action.")
        app.logger.exception("Database operation failed")
        return display_error(503, "The database is temporarily unavailable. Please retry shortly.")

    @app.errorhandler(500)
    def failure(err):
        return display_error(500, "We could not complete the request. Try again or contact your administrator.")

    for status in (400, 401, 403, 404, 413, 429):
        app.register_error_handler(status,
            lambda err: display_error(err.code, err.description))
    from .services.cleaning import InputError
    app.register_error_handler(InputError, lambda err: display_error(400, str(err)))
    return app

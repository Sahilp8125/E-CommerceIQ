import hashlib
import time

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..models import LoginAttempt, User, utcnow
from ..permissions import audit

bp = Blueprint("auth", __name__)
DUMMY_HASH = generate_password_hash("unassigned-account-timing")


def password_error(password):
    if not 12 <= len(password) <= 128:
        return "Use a password between 12 and 128 characters."
    return None


def consume_attempt(identifier):
    key = hashlib.sha256((request.remote_addr or "unknown").encode()).hexdigest()
    now = int(time.time())
    db.session.execute(delete(LoginAttempt).where(LoginAttempt.expires <= now))
    insert = sqlite_insert if db.engine.dialect.name == "sqlite" else pg_insert
    statement = insert(LoginAttempt).values(key=key, count=1, expires=now + 300)
    statement = statement.on_conflict_do_update(
        index_elements=["key"], set_={"count": LoginAttempt.count + 1}
    ).returning(LoginAttempt.count)
    keys = [key, hashlib.sha256(("account:" + identifier).encode()).hexdigest()]
    counts = [db.session.scalar(statement)]
    account = insert(LoginAttempt).values(key=keys[1], count=1, expires=now + 300)
    counts.append(db.session.scalar(account.on_conflict_do_update(
        index_elements=["key"], set_={"count": LoginAttempt.count + 1}
    ).returning(LoginAttempt.count)))
    db.session.commit()
    return keys, counts[0] > 35 or counts[1] > 8


@bp.route("/login", methods=["GET", "POST"])
def sign_in():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()[:254]
        password = request.form.get("password", "")
        keys, blocked = consume_attempt(identifier)
        if blocked:
            return render_template("login.html", error="Too many attempts. Try again in five minutes."), 429
        user = db.session.scalar(select(User).where(
            or_(User.email == identifier, User.username == identifier)))
        valid = len(password) <= 128 and check_password_hash(
            user.password_hash if user else DUMMY_HASH, password)
        if user and valid and user.active:
            session.clear()
            login_user(user, remember="remember" in request.form)
            user.last_login = utcnow()
            db.session.execute(delete(LoginAttempt).where(LoginAttempt.key == keys[1]))
            audit("Signed in", "Authentication", user_id=user.id)
            db.session.commit()
            return redirect(url_for("dashboard.home"))
        audit("Sign-in failed", "Authentication", result="Denied")
        db.session.commit()
        return render_template("login.html", error="Check your credentials or contact your administrator."), 401
    return render_template("login.html")


@bp.post("/logout")
@login_required
def sign_out():
    audit("Signed out", "Authentication")
    db.session.commit()
    session.pop("company_id", None)
    logout_user()
    return redirect(url_for("auth.sign_in"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    password_mode = request.args.get("tab") == "password"
    if request.method == "POST":
        if password_mode:
            password = request.form.get("password", "")
            error = password_error(password)
            old = request.form.get("current_password", "")
            if len(old) > 128 or not current_user.verify(old):
                error = "The current password is incorrect."
            if error:
                flash(error, "danger")
                return render_template("account.html", password_mode=True), 400
            current_user.set_password(password)
            current_user.session_version += 1
            login_user(current_user, remember=False)
            audit("Changed password", "Account")
        else:
            name = request.form.get("name", "").strip()
            if not 1 <= len(name) <= 120:
                flash("Enter a name up to 120 characters.", "danger")
                return render_template("account.html", password_mode=False), 400
            current_user.name = name
            audit("Updated profile", "Account")
        db.session.commit()
        flash("Account updated.", "success")
        return redirect(url_for("auth.account", tab="password" if password_mode else "profile"))
    return render_template("account.html", password_mode=password_mode)

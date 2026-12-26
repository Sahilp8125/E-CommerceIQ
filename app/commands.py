import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

import click
import pandas as pd
from flask import current_app
from sqlalchemy import select

from .extensions import db
from .models import Access, Batch, Company, Role, User
from .permissions import ROLES
from .services.cleaning import FIELDS, KINDS, InputError, auto_mapping, digest, line_key, load_table, validate
from .services.importing import MODES, import_rows

PROJECT_COMPANIES = ("Amazon", "Flipkart", "Myntra", "Zudio", "Meesho", "AJIO", "Reliance Trends")
PROJECT_EMAILS = {
    "super_admin": "admin@commerceiq.test", "company_admin": "manager@commerceiq.test",
    "company_analyst": "analyst@commerceiq.test", "company_viewer": "viewer@commerceiq.test",
}
CATALOG = (
    ("Wireless earphones", "Electronics", "Audio", 69), ("USB-C charging kit", "Electronics", "Accessories", 42),
    ("Smart desk speaker", "Electronics", "Audio", 119), ("Portable monitor", "Electronics", "Displays", 169),
    ("Studio track jacket", "Apparel", "Outerwear", 76), ("Everyday sneakers", "Apparel", "Footwear", 89),
    ("Cotton essentials set", "Apparel", "Basics", 35), ("Linen travel shirt", "Apparel", "Basics", 62),
    ("Studio desk lamp", "Home & Living", "Lighting", 52), ("Ceramic dinner set", "Home & Living", "Kitchen", 98),
    ("Bamboo storage set", "Home & Living", "Storage", 34), ("Ergonomic desk chair", "Home & Living", "Office", 159),
    ("Vitamin C serum", "Beauty", "Skincare", 28), ("Daily care kit", "Beauty", "Skincare", 42),
    ("Resistance band kit", "Sports", "Fitness", 24), ("Trail duffel bag", "Sports", "Outdoor", 74),
)
MONTHS = [date(2024 + month // 12, month % 12 + 1, 1) for month in range(36)]
REGIONS = [("Satara", "Maharashtra", "India", "Maharashtra"),
           ("Pune", "Maharashtra", "India", "Maharashtra"),
           ("Kolhapur", "Maharashtra", "India", "Maharashtra")]
VILLAGES = {"Satara": ("Wai", "Medha", "Panchgani", "Umbraj"),
            "Pune": ("Loni Kalbhor", "Uruli Kanchan", "Wagholi", "Pirangut"),
            "Kolhapur": ("Panhala", "Gargoti", "Hupari", "Kagal")}


def initialize_roles():
    for code, name in ROLES.items():
        if not db.session.get(Role, code):
            db.session.add(Role(code=code, name=name))
    db.session.commit()


def project_dataset(index):
    randomizer = random.Random(300 + index)
    files = {key: [] for key in KINDS}
    products = []
    for offset, (name, category, subcategory, price) in enumerate(CATALOG, 1):
        product = dict(product_id=f"SKU-{offset:03}", product_name=name, category=category, subcategory=subcategory)
        files["products"].append(product)
        products.append((product, price))
    for m, when in enumerate(MONTHS):
        count = int((24 + m * 1.22 + 12 * (when.month in {10, 11, 12})
                     + randomizer.randint(-7, 7)) * (1.38 if index == 0 else 1 - index * .05))
        for i in range(count):
            stamp = when + timedelta(days=randomizer.randrange(27))
            location = randomizer.choice(REGIONS)
            customer = randomizer.randint(1, 365)
            status = randomizer.choices(("Delivered", "Pending", "Returned", "Cancelled"), (89, 4, 4, 3))[0]
            ship_mode = randomizer.choices(("Standard Class", "Second Class", "First Class", "Same Day"),
                                          (66, 21, 10, 3))[0]
            order_id = f"SO-{when:%y%m}-{i+1:04}"
            order = dict(order_id=order_id, order_date=stamp,
                         ship_mode=ship_mode, customer_id=f"C-{customer:04}",
                         segment=("Consumer", "Corporate", "Home Office")[customer % 3],
                         region=location[0], city=randomizer.choice(VILLAGES[location[0]]), state=location[1], country=location[2],
                         market=location[3], priority=randomizer.choice(("Low", "Medium", "High", "Critical")),
                         status=status, payment=randomizer.choice(("UPI", "Credit Card", "Debit Card", "Net Banking", "Cash on Delivery")),
                         year=stamp.year)
            if status in {"Delivered", "Returned"}:
                order["ship_date"] = stamp + timedelta(days=randomizer.randint(1, 7))
            for line, (product, price) in enumerate(randomizer.sample(products, randomizer.choices((1, 2, 3), (75, 20, 5))[0]), 1):
                qty = randomizer.randint(1, 8)
                discount = randomizer.choice((0, 0.05, 0.1, 0.15, 0.20, 0.33, 0.5))
                cost = round(price * randomizer.uniform(0.49, 0.76), 2)
                sales = round(qty * price * (1 - discount), 2)
                shipping = randomizer.randint(4, 28)
                profit = round(sales - (qty * cost) - shipping - 2, 2)
                item = dict(order, **product, line_id=str(line), sales=sales, quantity=qty,
                            discount=discount, profit=profit, shipping_cost=shipping,
                            unit_price=price, unit_cost=cost, cogs=round(qty * cost, 2),
                            other_expenses=2, rating=randomizer.randint(3, 5))
                files["sales"].append(item)
                if status == "Returned":
                    files["returns"].append(dict(product, return_id=f"RT-{order_id}-{line}", order_id=order_id,
                                                  return_date=stamp + timedelta(days=11), quantity=qty, refund=sales))
        for i, (product, price) in enumerate(products):
            qty = randomizer.randint(32, 180)
            cost = round(price * .58, 2)
            files["purchases"].append(dict(
                product, purchase_id=f"PO-{when:%Y%m}-{i//4 + 1}", line_id=str(i + 1), purchase_date=when,
                quantity=qty, unit_cost=cost, amount=round(qty * cost, 2), charges=8,
                supplier=("Northline Supply", "Mosaic Wholesale", "Bay Commerce", "Union Goods")[i//4],
                payment_status="Paid"))
            if m == len(MONTHS) - 1:
                opening, sold, returned = randomizer.randint(1, 35), randomizer.randint(20, qty), randomizer.randint(0, 4)
                adjustment = -max(0, opening + qty - sold + returned - i % 11) if i % 4 == 0 else 0
                files["inventory"].append(dict(product, snapshot_date=when + timedelta(days=25), opening=opening,
                                               purchased=qty, sold=sold, returned=returned, adjustment=adjustment,
                                               unit_cost=cost, reorder_level=10))
    return files


def register(app):
    @app.cli.command("init-roles")
    def init_roles():
        """Create or verify the built-in roles."""
        initialize_roles()
        click.echo("Roles initialized.")

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt=True)
    @click.password_option()
    def create_admin(email, name, password):
        """Create the first Super Admin using a hidden password prompt."""
        from .routes.auth import password_error
        if db.session.scalar(select(User.id).where(User.role == "super_admin").limit(1)):
            raise click.ClickException("A Super Admin already exists. Manage additional admins in the application.")
        if password_error(password):
            raise click.ClickException(password_error(password))
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254 or not name.strip() or len(name) > 120:
            raise click.ClickException("Enter a valid email address and name.")
        initialize_roles()
        user = User(name=name.strip(), email=email.strip().lower(), role="super_admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Created Super Admin {user.email}.")

    @app.cli.command("reset-password")
    @click.option("--email", prompt=True)
    @click.password_option()
    def reset_password(email, password):
        """Set a new password and invalidate previous sessions for an account."""
        from .routes.auth import password_error
        if password_error(password):
            raise click.ClickException(password_error(password))
        user = db.session.scalar(select(User).where(User.email == email.strip().lower()))
        if not user:
            raise click.ClickException("No account matched that email.")
        user.set_password(password)
        user.session_version += 1
        db.session.commit()
        click.echo("Password updated.")

    @app.cli.command("seed-project")
    @click.option("--accounts", is_flag=True, help="Create four project login accounts on SQLite.")
    def seed_project(accounts):
        """Create generated project companies, transactions and optional local accounts."""
        password = None
        if accounts and not current_app.config["LOCAL_DATABASE"]:
            raise click.ClickException("Project login accounts require local SQLite mode.")
        if accounts:
            from .routes.auth import password_error
            password = click.prompt("Password for the four local project accounts",
                                    hide_input=True, confirmation_prompt=True)
            if password_error(password):
                raise click.ClickException(password_error(password))
        initialize_roles()
        seeded = []
        for index, name in enumerate(PROJECT_COMPANIES):
            code = name.upper().replace(" ", "-")
            company = db.session.scalar(select(Company).where(Company.code == code))
            if company and not company.sample:
                click.echo(f"Skipped existing live company {name}.")
                continue
            if not company:
                company = Company(name=name, code=code, industry="Retail", company_type="Retailer",
                                  currency="INR", sample=True)
                db.session.add(company)
                db.session.flush()
            seeded.append(company.id)
            data = project_dataset(index)
            for kind, raw in data.items():
                filename = f"synthetic-{code.lower()}-{kind}.xlsx"
                if db.session.scalar(select(Batch.id).where(Batch.company_id == company.id, Batch.filename == filename)):
                    continue
                rows, errors, metrics = validate(pd.DataFrame(raw, columns=FIELDS[kind]), kind,
                                                 {key: key for key in FIELDS[kind]})
                if errors:
                    raise click.ClickException(f"Invalid seed data for {name}: {errors[0]}")
                import_rows(company.id, kind, rows, errors, metrics, filename=filename,
                            file_hash=digest(raw), sample=True)
            db.session.commit()
            click.echo(f"Seeded {name} (project data).")
        if accounts and seeded:
            project_accounts(seeded[0], password)

    @app.cli.command("import-file")
    @click.argument("company_code")
    @click.argument("kind", type=click.Choice(list(KINDS)))
    @click.argument("file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.option("--sheet", default=None)
    @click.option("--mode", type=click.Choice(list(MODES)), default="skip")
    @click.option("--sample", is_flag=True)
    @click.option("--confirm-replace", is_flag=True)
    def import_file(company_code, kind, file, sheet, mode, sample, confirm_replace):
        """Validate and import a file using automatic header mapping."""
        company = db.session.scalar(select(Company).where(Company.code == company_code.upper(), Company.active))
        if not company:
            raise click.ClickException("Choose an active company code.")
        if file.suffix.lower() not in {".csv", ".xlsx"}:
            raise click.ClickException("Use a CSV or XLSX file.")
        if file.stat().st_size > current_app.config["MAX_CONTENT_LENGTH"]:
            raise click.ClickException("The file exceeds the configured upload limit.")
        try:
            _, chosen, frame = load_table(file, sheet)
            rows, errors, metrics = validate(frame, kind, auto_mapping(frame.columns, kind))
            batch = import_rows(company.id, kind, rows, errors, metrics, filename=file.name[:255],
                                file_hash=digest(file.read_bytes()), worksheet=chosen,
                                mode=mode, sample=sample, confirmed=confirm_replace)
            db.session.commit()
        except InputError as exc:
            db.session.rollback()
            raise click.ClickException(str(exc)) from exc
        click.echo(f"Batch {batch.id}: {json.dumps(batch.metrics)}")

    @app.cli.command("write-sample-data")
    @click.option("--folder", default="sample_data", type=click.Path(path_type=Path))
    def write_sample_data(folder):
        """Write project Excel examples for all five import types."""
        folder.mkdir(parents=True, exist_ok=True)
        for kind, raw in project_dataset(0).items():
            df = pd.DataFrame(raw, columns=FIELDS[kind])
            with pd.ExcelWriter(folder / f"synthetic-{kind}.xlsx", engine="openpyxl") as workbook:
                df.to_excel(workbook, index=False, sheet_name="Cleaned_data" if kind == "sales" else "Records")
        click.echo(f"Wrote five project workbooks to {folder}.")


def project_accounts(company_id, password):
    for code, name in ROLES.items():
        email = PROJECT_EMAILS[code]
        user = db.session.scalar(select(User).where(User.email == email))
        account_name = name
        if user and (user.name != account_name or user.role != code):
            click.echo(f"Kept existing account {email}.")
            continue
        if user:
            user.name = account_name
            user.session_version += 1
            user.set_password(password)
        else:
            user = User(name=account_name, email=email, role=code)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            if code != "super_admin":
                db.session.add(Access(user_id=user.id, company_id=company_id))
        click.echo(f"{name}: {email}")
    db.session.commit()

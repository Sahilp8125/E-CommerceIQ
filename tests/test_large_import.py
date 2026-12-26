from datetime import date, timedelta

from openpyxl import Workbook
from sqlalchemy import func, select

from app.extensions import db
from app.models import Batch, Sale


def test_imports_51271_excel_rows_with_reference_headers(app, tmp_path):
    file = tmp_path / "synthetic-reference-shape.xlsx"
    workbook = Workbook(write_only=True)
    workbook.create_sheet("KPI").append(["Ignored"])
    data = workbook.create_sheet("Cleaned_data")
    data.append(["order_id", "order_date", "ship_date", "ship_mode", "Customer name", "segment",
                 "state", "country", "market", "region", "product_id", "category", "sub_category",
                 "product_name", "sales", "quantity", "discount", "profit", "shipping_cost",
                 "order_priority", "year"])
    workbook.create_sheet("Pivot tables").append(["Ignored"])
    workbook.create_sheet("Dashboard").append(["Ignored"])
    start = date(2024, 1, 1)
    for index in range(51271):
        order = index // 2
        day = start + timedelta(days=order % 366)
        product = index % 32
        data.append([f"ORDER-{order}", day, day + timedelta(days=3), "Standard",
                     f"Sample customer {order % 2200}", "Consumer", "Karnataka",
                     "India", "APAC", "South", f"SKU-{product}", "Technology", "Accessories",
                     f"Sample product {product}", 100, 2, .15, -2 if index % 2 else 10, 4, "High", day.year])
    workbook.save(file)
    result = app.test_cli_runner().invoke(args=["import-file", "ALPHA", "sales", str(file), "--sample"])
    assert result.exit_code == 0, result.output + str(result.exception)
    with app.app_context():
        batch = db.session.scalar(select(Batch))
        count, orders, sales, profit = db.session.execute(select(
            func.count(Sale.id), func.count(func.distinct(Sale.order_id)), func.sum(Sale.sales),
            func.sum(Sale.profit))).one()
        assert batch.worksheet == "Cleaned_data"
        assert batch.metrics["imported"] == count == 51271
        assert batch.metrics["invalid"] == batch.metrics["duplicates"] == 0
        assert orders == 25636
        assert sales == 5_127_100
        assert profit == 205_090

import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from zipfile import BadZipFile, ZipFile

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


class InputError(ValueError):
    pass


KINDS = {
    "sales": "Sales and orders", "products": "Product master",
    "purchases": "Purchase transactions", "returns": "Returns and refunds",
    "inventory": "Inventory",
}
PRODUCT = "product_id product_name category subcategory"
FIELDS = {
    "sales": ("order_id line_id order_date ship_date ship_mode customer_id customer_name "
              "segment state country market region city " + PRODUCT +
              " sales quantity discount profit shipping_cost priority year unit_price "
              "unit_cost cogs other_expenses payment status rating").split(),
    "products": PRODUCT.split(),
    "purchases": ("purchase_id line_id purchase_date supplier " + PRODUCT +
                  " quantity unit_cost amount charges payment_status").split(),
    "returns": ("return_id order_id return_date " + PRODUCT + " quantity refund").split(),
    "inventory": (PRODUCT + " snapshot_date opening purchased sold returned adjustment reorder_level unit_cost").split(),
}
REQUIRED = {
    "sales": {"order_id", "order_date", "product_id", "quantity", "sales"},
    "products": {"product_id", "product_name"},
    "purchases": {"purchase_id", "purchase_date", "product_id", "quantity"},
    "returns": {"return_id", "order_id", "return_date", "product_id", "quantity"},
    "inventory": {"product_id", "snapshot_date"},
}
ALIASES = {
    "order_number": "order_id", "order_line_id": "line_id", "purchase_line_id": "line_id",
    "row_id": "line_id", "revenue": "sales", "sales_amount": "sales", "net_sales": "sales",
    "item_name": "product_name", "item_id": "product_id", "product_code": "product_id",
    "customer": "customer_name", "net_profit": "profit", "reported_profit": "profit",
    "purchase_price": "unit_cost", "unit_purchase_price": "unit_cost", "cost_price": "unit_cost",
    "unit_cost_price": "unit_cost", "units_sold": "quantity", "quantity_purchased": "quantity",
    "units_purchased": "quantity", "sub_category": "subcategory", "order_priority": "priority",
    "order_status": "status", "payment_mode": "payment", "payment_method": "payment",
    "customer_rating": "rating", "discount_percentage": "discount", "customer_segment": "segment",
    "shipping_date": "ship_date", "shipping_mode": "ship_mode", "district": "region", "village": "city", "village_name": "city",
    "shipping_charge": "shipping_cost", "unit_selling_price": "unit_price", "cost_of_goods_sold": "cogs",
    "purchase_amount": "amount", "additional_purchase_charges": "charges",
    "refund_amount": "refund", "returned_quantity": "quantity", "opening_stock": "opening",
    "purchased_quantity": "purchased", "sold_quantity": "sold", "stock_adjustments": "adjustment",
}
DATES = {"order_date", "ship_date", "purchase_date", "return_date", "snapshot_date"}
INTS = {"quantity", "year", "opening", "purchased", "sold", "returned", "adjustment", "reorder_level"}
NUMBERS = {"sales", "discount", "profit", "shipping_cost", "unit_price", "unit_cost",
           "cogs", "other_expenses", "rating", "amount", "charges", "refund"}
TITLE = {"category", "subcategory", "status", "segment", "ship_mode", "priority", "payment_status"}
STATUS = {"canceled": "Cancelled", "cancel": "Cancelled", "complete": "Delivered",
          "completed": "Delivered", "return": "Returned", "processing": "Pending"}
PAYMENT = {"upi": "UPI", "cod": "Cash on Delivery", "cash on delivery": "Cash on Delivery",
           "net banking": "Net Banking"}
LENGTHS = {"product_name": 250, "customer_name": 250, "category": 160, "subcategory": 160,
           "supplier": 160, "status": 50, "ship_mode": 80, "priority": 80, "payment": 80,
           "payment_status": 60, "segment": 100, "country": 100, "state": 100,
           "city": 100, "region": 100, "market": 100}
MAX_ROWS = 250_000


def normalize(header):
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().casefold()).strip("_")


def auto_mapping(headers, kind):
    mapping = {}
    for header in headers:
        raw = normalize(header)
        name = ("returned" if kind == "inventory" and raw == "returned_quantity"
                else ALIASES.get(raw, raw))
        if name in FIELDS[kind]:
            mapping.setdefault(name, header)
    return mapping


def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")
    return sha256(value).hexdigest()


def load_table(path, sheet=None, preview=False):
    limit = 20 if preview else MAX_ROWS + 1
    try:
        if path.suffix.lower() == ".csv":
            raw = path.read_bytes()
            try:
                content = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                content = raw.decode("cp1252")
            if "\0" in content:
                raise InputError("The CSV contains binary data.")
            sample = content[:8192]
            try:
                delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
            except csv.Error:
                delimiter = ","
            rows = csv.reader(io.StringIO(content, newline=""), delimiter=delimiter, strict=True)
            headers = next(rows, [])
            check_headers(headers)
            from itertools import islice
            records = []
            for index, row in enumerate(islice(rows, limit), start=2):
                if len(row) > len(headers):
                    raise InputError(f"CSV record {index} has more values than the header.")
                records.append(row + [None] * (len(headers) - len(row)))
            frame = pd.DataFrame(records, columns=[name.strip() for name in headers], dtype=object)
            return [], None, frame
        with ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > 350 * 1024**2:
                raise InputError("The expanded workbook exceeds 350 MB.")
        book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        try:
            hidden = {"kpi", "dashboard", "pivot_tables"}
            choices = [name for name in book.sheetnames if normalize(name) not in hidden]
            preferred = next((name for name in choices if normalize(name) == "cleaned_data"), None)
            chosen = sheet or preferred or next(iter(choices), None)
            if chosen not in choices:
                raise InputError("Select a worksheet containing source records.")
            return choices, chosen, sheet_frame(book[chosen], limit)
        finally:
            book.close()
    except InputError:
        raise
    except (OSError, ValueError, KeyError, csv.Error, BadZipFile, InvalidFileException) as exc:
        raise InputError("The file could not be read as a tabular CSV or XLSX workbook.") from exc


def check_headers(headers):
    names = [str(name).strip() if name is not None else "" for name in headers]
    if not names or len(names) > 150 or not all(names) or len(set(names)) != len(names):
        raise InputError("Use one header row with 1–150 unique, non-empty column names.")


def sheet_frame(sheet, limit):
    header_rows = sheet.iter_rows(max_row=1, max_col=151, values_only=True)
    headers = list(next(header_rows, ()))
    header_rows.close()
    while headers and headers[-1] is None:
        headers.pop()
    check_headers(headers)
    from itertools import islice
    rows = sheet.iter_rows(min_row=2, max_col=len(headers), values_only=True)
    return pd.DataFrame(islice(rows, limit),
                        columns=[str(name).strip() for name in headers], dtype=object)


def parse_value(field, raw):
    if raw is None or pd.isna(raw) or not str(raw).strip():
        return None
    value = re.sub(r"\s+", " ", str(raw)).strip()
    if field in DATES:
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        if not re.search(r"[-/]", value):
            raise ValueError("Use a date such as 2025-03-15.")
        try:
            return pd.Timestamp(value).date()
        except (ValueError, OverflowError):
            raise ValueError("Use a valid date such as 2025-03-15.") from None
    if field in INTS | NUMBERS:
        percent = field == "discount" and value.endswith("%")
        try:
            number = Decimal(value.rstrip("%").replace(",", "") if percent else value.replace(",", ""))
        except InvalidOperation:
            raise ValueError("Enter a valid number.") from None
        if not number.is_finite() or abs(number) >= Decimal("1000000000000"):
            raise ValueError("Enter a finite number below one trillion.")
        if field in INTS:
            lower = -2147483648 if field == "adjustment" else 1 if field == "quantity" else 0
            if number != number.to_integral_value() or not lower <= number <= 2147483647:
                raise ValueError("Enter a whole number in the supported range.")
            if field == "year" and not 1900 <= number <= 9999:
                raise ValueError("Enter a four-digit year (1900–9999).")
            return int(number)
        if field == "discount":
            if percent or number > 1:
                number /= 100
            if not 0 <= number <= 1:
                raise ValueError("Enter a discount from 0% to 100%.")
        elif field == "rating" and not 0 <= number <= 5:
            raise ValueError("Enter a rating from 0 to 5.")
        elif field != "profit" and number < 0:
            raise ValueError("Enter a non-negative amount.")
        places = 6 if field == "discount" else 2 if field == "rating" else 4
        return number.quantize(Decimal(1).scaleb(-places))
    if len(value) > LENGTHS.get(field, 120):
        raise ValueError(f"Use at most {LENGTHS.get(field, 120)} characters.")
    if field == "status":
        return STATUS.get(value.casefold(), value.title())
    if field == "payment":
        return PAYMENT.get(value.casefold(), value.title())
    return value.title() if field in TITLE else value


def line_key(kind, row):
    if kind in {"sales", "purchases"}:
        order = row["order_id" if kind == "sales" else "purchase_id"]
        # A supplied line ID stays stable when amounts, quantities or products change.
        if row.get("line_id"):
            return "line:" + digest((order, row["line_id"]))
        return "values:" + digest(row)
    if kind == "inventory":
        return (row["product_id"], row["snapshot_date"])
    return row["product_id" if kind == "products" else "return_id"]


def validate(frame, kind, mapping):
    if len(frame) > MAX_ROWS:
        raise InputError(f"Split large files into at most {MAX_ROWS:,} rows each.")
    if any(target not in FIELDS[kind] or source not in frame.columns
           for target, source in mapping.items()) or len(set(mapping.values())) != len(mapping):
        raise InputError("Map each field to a distinct source column.")
    missing = REQUIRED[kind] - mapping.keys()
    if missing:
        raise InputError("Map required columns: " + ", ".join(sorted(missing)) + ".")
    targets = list(mapping)
    data = frame[[mapping[target] for target in targets]]
    values = data.to_numpy(dtype=object, copy=False)
    absent = data.isna().to_numpy() | (values == "")
    total, invalid, duplicates, missing_values = 0, 0, 0, 0
    rows, errors, seen = [], [], set()
    for number, (raw, missing_row) in enumerate(zip(values, absent), start=2):
        blank = [bool(empty) or (isinstance(value, str) and not value.strip())
                 for empty, value in zip(missing_row, raw)]
        if all(blank):
            continue
        total += 1
        missing_values += int(np.count_nonzero(blank))
        row = {}
        error_count = len(errors)

        def add(field, original, message, correction):
            errors.append(dict(row_number=number, field=field,
                               original=str(original if original is not None else "")[:1000],
                               message=message, correction=correction))

        for field, value in zip(targets, raw):
            try:
                row[field] = parse_value(field, value)
            except ValueError as exc:
                add(field, value, "Invalid value.", str(exc))
        for field in sorted(REQUIRED[kind]):
            if field in row and row[field] is None:
                add(field, "", "Required value is missing.", "Provide a value in the source file.")
        if row.get("ship_date") and row.get("order_date") and row["ship_date"] < row["order_date"]:
            add("ship_date", row["ship_date"], "Shipping precedes the order.", "Check both dates.")
        if kind == "purchases" and row.get("amount") is None:
            if row.get("unit_cost") is None or not row.get("quantity"):
                add("amount", "", "Purchase amount is unavailable.", "Enter amount or both unit cost and quantity.")
            elif row["quantity"] * row["unit_cost"] >= Decimal("1000000000000"):
                add("amount", "", "Calculated purchase amount exceeds the limit.",
                    "Check the quantity and unit cost or provide the total purchase amount.")
        if len(errors) != error_count:
            invalid += 1
            continue
        row = {key: value for key, value in row.items() if value is not None}
        key = line_key(kind, row)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        rows.append((key, row))
    cells = total * len(targets)
    return rows, errors, dict(total=total, valid=len(rows), invalid=invalid,
                              duplicates=duplicates, missing=missing_values,
                              completeness=round(100 * (cells - missing_values) / cells, 2) if cells else 0)

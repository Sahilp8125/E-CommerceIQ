import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal
from itertools import islice
from xml.sax.saxutils import escape

from flask import send_file
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle


def spreadsheet_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    if isinstance(value, datetime) and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def format_cell(value):
    if value is None:
        return "N/A"
    if isinstance(value, (float, Decimal)):
        return f"{value:,.2f}"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def pdf_chart(rows, headers):
    if len(headers) < 2 or len(rows) < 2:
        return None
    points = [(str(row[0])[:16], float(row[1])) for row in rows[:9]
              if len(row) > 1 and isinstance(row[1], (int, float, Decimal))]
    if len(points) < 2 or all(amount == 0 for _, amount in points):
        return None
    drawing = Drawing(620, 150)
    graph = VerticalBarChart()
    graph.x, graph.y, graph.width, graph.height = 55, 42, 555, 95
    graph.data = [[amount for _, amount in points]]
    graph.categoryAxis.categoryNames = [label for label, _ in points]
    graph.categoryAxis.labels.fontSize = 7
    graph.categoryAxis.labels.angle = 20
    graph.categoryAxis.labels.dy = -14
    graph.bars[0].fillColor = colors.HexColor("#2855e7")
    drawing.add(graph)
    return drawing


def pdf_data(stream, headers, source, meta):
    all_rows = list(islice(source, 251))
    rows = all_rows[:250]
    title = meta.get("title", "E-CommereceIQ report")
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=35, rightMargin=35,
                            topMargin=30, bottomMargin=32, title=title, author="E-CommereceIQ")
    style = getSampleStyleSheet()
    style.add(ParagraphStyle(name="CellText", fontName="Helvetica", fontSize=8, leading=11, alignment=TA_LEFT))
    style.add(ParagraphStyle(name="ColumnText", parent=style["CellText"], fontName="Helvetica-Bold",
                             textColor=colors.white))
    blue = colors.HexColor("#14284d")
    story = [Paragraph("E-CommereceIQ", style["Heading3"]), Paragraph(escape(title), style["Title"]),
             Paragraph(escape(meta.get("company", "")), style["Heading2"]),
             Paragraph(escape(meta.get("range", "All available data")), style["Normal"]),
             Paragraph(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", style["Normal"]),
             Spacer(1, 10)]
    if meta.get("summary"):
        story.append(Paragraph(escape(meta["summary"]), style["Normal"]))
        story.append(Spacer(1, 8))
    drawing = pdf_chart(rows, headers) if meta.get("chart") else None
    if drawing:
        story.append(drawing)
    if not rows:
        story.append(Paragraph("No matching records.", style["Normal"]))
    # Wide datasets are printed as column groups with the first identifier repeated.
    cols = list(range(len(headers)))
    groups = [cols] if len(cols) <= 9 else [[0] + cols[i:i + 8] for i in range(1, len(cols), 8)]
    for group in groups:
        cells = [[Paragraph(escape(str(headers[i])), style["ColumnText"]) for i in group]]
        for row in rows:
            cells.append([Paragraph(escape(format_cell(row[i])[:650]), style["CellText"]) for i in group])
        table = LongTable(cells, colWidths=[doc.width / len(group)] * len(group), repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), blue), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef3fb")]),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([table, Spacer(1, 12)])
    if len(all_rows) > 250:
        story.append(Paragraph("Showing the first 250 rows. The CSV and Excel exports include all rows.", style["Normal"]))
    if meta.get("insights"):
        story.append(Paragraph("Business insights", style["Heading2"]))
        for insight in meta["insights"]:
            story.append(Paragraph(escape(insight["title"] + " · " + insight["observation"]), style["Normal"]))

    def footer(canvas, _):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(blue)
        canvas.drawString(35, 17, "E-CommereceIQ  /  Smart Business Analytics")
        canvas.drawRightString(landscape(A4)[0] - 35, 17, f"Page {canvas.getPageNumber()}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def download(fmt, name, headers, rows, meta=None):
    data = io.BytesIO()
    if fmt == "csv":
        output = io.TextIOWrapper(data, encoding="utf-8-sig", newline="")
        writer = csv.writer(output)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([spreadsheet_cell(value) for value in row])
        output.flush()
        output.detach()
        mimetype = "text/csv"
    elif fmt == "xlsx":
        book = Workbook(write_only=True)
        sheet = book.create_sheet("Report")
        sheet.freeze_panes = "A2"
        first = []
        for header in headers:
            cell = WriteOnlyCell(sheet, value=header)
            cell.fill = PatternFill("solid", fgColor="14284D")
            cell.font = Font(bold=True, color="FFFFFF")
            first.append(cell)
        sheet.append(first)
        for row in rows:
            sheet.append([spreadsheet_cell(value) for value in row])
        book.save(data)
        mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        pdf_data(data, headers, rows, meta or {})
        mimetype = "application/pdf"
    data.seek(0)
    return send_file(data, mimetype=mimetype, as_attachment=True, download_name=f"{name}.{fmt}")

import io
import json
import re
import tempfile
import zipfile
from datetime import date, datetime
from decimal import Decimal

from django.conf import settings
from django.core import serializers
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from .. import models as m

PHOTO_NAME = re.compile(r"(products|bills)/[0-9a-f]{32}\.(jpg|png|webp)")
BROWN, CREAM, ORANGE = "4A2A1A", "F6EAD7", "D9641E"
MONEY_FORMAT = '[>=10000000]"₹"##\\,##\\,##\\,##0.00;[>=100000]"₹"##\\,##\\,##0.00;"₹"##,##0.00'
FORMATS = {"money": MONEY_FORMAT, "number": "#,##0.###", "percent": '0.0"%"', "date": "dd/mm/yyyy"}


def indian_number(value, places=2):
    """1234567.5 -> 12,34,567.50"""
    value = Decimal(value).quantize(Decimal(1).scaleb(-places))
    sign = "-" if value < 0 else ""
    whole, _, part = f"{abs(value):f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return sign + ",".join([*groups, tail]) + (f".{part}" if part else "")


def show(value, kind):
    if value is None or value == "":
        return "–" if kind in ("money", "percent") else ""
    if kind == "money":
        text = indian_number(value)
        return f"-₹{text[1:]}" if text.startswith("-") else f"₹{text}"
    if kind == "number":
        return indian_number(value, 3).rstrip("0").rstrip(".")
    if kind == "percent":
        return f"{Decimal(value):.1f}%"
    return value.strftime("%d/%m/%Y") if isinstance(value, date) else str(value)


# ---------------------------------------------------------------- Excel


def _put(sheet, row, column, value, kind="text", bold=False, fill=None, color=None):
    cell = sheet.cell(row, column)
    if isinstance(value, datetime):
        value = timezone.localtime(value).replace(tzinfo=None)
    if isinstance(value, (dict, list)):
        value = json.dumps(value, default=str)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # typed text is never treated as a formula
    if kind in FORMATS and value not in (None, ""):
        cell.number_format = FORMATS[kind]
    cell.font = Font(name="Calibri", bold=bold, color=color)
    if fill:
        cell.fill = PatternFill("solid", fgColor=fill)
    return cell


def _fit(sheet, widths):
    for index, width in widths.items():
        sheet.column_dimensions[get_column_letter(index)].width = min(max(width + 3, 11), 46)


def report_excel(report):
    book = Workbook()
    book.remove(book.active)
    for part in report["sections"]:
        sheet = book.create_sheet(part["title"][:31])
        _put(sheet, 1, 1, f"{m.BusinessProfile.load().name}: {report['title']}", bold=True).font = Font(
            name="Calibri", bold=True, size=14, color=BROWN)
        _put(sheet, 2, 1, f"{report['from']:%d/%m/%Y} to {report['to']:%d/%m/%Y}")
        if part["note"]:
            _put(sheet, 3, 1, part["note"])
        row, widths = 5, {}
        for i, col in enumerate(part["columns"], 1):
            cell = _put(sheet, row, i, col["label"], bold=True, fill=BROWN, color="FFFFFF")
            cell.alignment = Alignment(horizontal="left" if col["type"] in ("text", "date") else "right")
            widths[i] = len(col["label"])
        for item in part["rows"]:
            row += 1
            for i, col in enumerate(part["columns"], 1):
                value = item.get(col["key"])
                _put(sheet, row, i, value, col["type"], bold=bool(item.get("strong")))
                widths[i] = max(widths[i], len(show(value, col["type"])))
        if part["totals"]:
            row += 1
            for i, col in enumerate(part["columns"], 1):
                value = "Total" if i == 1 else part["totals"].get(col["key"])
                _put(sheet, row, i, value, "text" if i == 1 else col["type"], bold=True, fill=CREAM)
                widths[i] = max(widths[i], len(show(value, "text" if i == 1 else col["type"])))
        sheet.freeze_panes = "A6"
        _fit(sheet, widths)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


EXPORT_TABLES = [
    ("Products", m.Product.objects.filter(is_deleted=False), [
        ("Name", "name", "text"), ("Category", "category.name", "text"), ("Selling price", "selling_price", "money"),
        ("Production cost", "production_cost", "money"), ("Unit", "unit", "text"),
        ("Available", "available_quantity", "number"), ("Active", "is_active", "text")]),
    ("Bills", m.Sale.objects.order_by("sold_at"), [
        ("Bill", "bill_number", "text"), ("Date and time", "sold_at", "datetime"), ("Subtotal", "subtotal", "money"),
        ("Discount", "discount", "money"), ("Total", "total", "money"), ("Paid by", "get_payment_method_display", "text"),
        ("Status", "get_status_display", "text"), ("Cancel reason", "cancel_reason", "text"), ("Note", "note", "text")]),
    ("Items sold", m.SaleItem.objects.select_related("sale").order_by("id"), [
        ("Bill", "sale.bill_number", "text"), ("Date", "sale.business_date", "date"), ("Status", "sale.get_status_display", "text"),
        ("Product", "product_name", "text"), ("Quantity", "quantity", "number"), ("Unit", "unit", "text"),
        ("Price", "unit_price", "money"), ("Line total", "line_total", "money"),
        ("After discount", "net_total", "money"), ("Cost", "cost", "money")]),
    ("Expenses", m.Expense.objects.select_related("category").order_by("date", "id"), [
        ("Date", "date", "date"), ("Category", "category.name", "text"), ("Type", "get_kind_display", "text"),
        ("Description", "description", "text"), ("Quantity", "quantity", "number"), ("Amount", "amount", "money"),
        ("Paid by", "get_payment_method_display", "text"), ("Supplier", "supplier", "text")]),
    ("Ingredients", m.Ingredient.objects.all(), [
        ("Name", "name", "text"), ("Unit", "unit", "text"), ("Opening stock", "opening_stock", "number"),
        ("In stock", "current_stock", "number"), ("Latest price", "purchase_price", "money"),
        ("Average cost", "average_cost", "money"), ("Minimum", "minimum_stock", "number")]),
    ("Ingredient usage", m.IngredientUsage.objects.select_related("ingredient").order_by("date", "id"), [
        ("Date", "date", "date"), ("Ingredient", "ingredient.name", "text"), ("Quantity", "quantity", "number"),
        ("Unit", "ingredient.unit", "text"), ("Cost", "cost", "money"), ("Reason", "get_reason_display", "text"), ("Note", "note", "text")]),
    ("Recipes", m.RecipeItem.objects.select_related("recipe__product", "ingredient"), [
        ("Product", "recipe.product.name", "text"), ("Batch makes", "recipe.batch_yield", "number"),
        ("Ingredient", "ingredient.name", "text"), ("Quantity", "quantity", "number"), ("Unit", "ingredient.unit", "text")]),
    ("Production", m.ProductionBatch.objects.select_related("product").order_by("date", "id"), [
        ("Date", "date", "date"), ("Product", "product.name", "text"), ("Quantity", "quantity", "number"),
        ("Total cost", "total_cost", "money"), ("Cost per unit", "unit_cost", "money"), ("Note", "note", "text")]),
    ("Wastage", m.Wastage.objects.select_related("product").order_by("date", "id"), [
        ("Date", "date", "date"), ("Product", "product.name", "text"), ("Quantity", "quantity", "number"),
        ("Cost", "cost", "money"), ("Reason", "get_reason_display", "text"), ("Note", "note", "text")]),
    ("Cash added or taken", m.CashAdjustment.objects.order_by("date", "id"), [
        ("Date", "date", "date"), ("Type", "get_direction_display", "text"), ("Amount", "amount", "money"), ("Note", "note", "text")]),
    ("Daily closings", m.DailyClosing.objects.order_by("date"), [
        ("Date", "date", "date"), ("Opening", "opening_cash", "money"), ("Cash sales", "cash_sales", "money"),
        ("Cash expenses", "cash_expenses", "money"), ("Added / taken", "adjustments", "money"),
        ("Expected", "expected_cash", "money"), ("Counted", "actual_cash", "money"), ("Difference", "difference", "money"),
        ("UPI sales", "upi_sales", "money"), ("UPI expenses", "upi_expenses", "money"), ("Note", "note", "text")]),
]


def _read(obj, path):
    for name in path.split("."):
        obj = getattr(obj, name)
    obj = obj() if callable(obj) else obj
    return ("Yes" if obj else "No") if isinstance(obj, bool) else obj


def full_excel():
    book = Workbook()
    book.remove(book.active)
    for title, queryset, columns in EXPORT_TABLES:
        sheet = book.create_sheet(title)
        widths = {}
        for i, (heading, _, _) in enumerate(columns, 1):
            _put(sheet, 1, i, heading, bold=True, fill=BROWN, color="FFFFFF")
            widths[i] = len(heading)
        for r, obj in enumerate(queryset.all(), 2):
            for i, (_, path, kind) in enumerate(columns, 1):
                value = _read(obj, path)
                cell = _put(sheet, r, i, value, kind)
                if kind == "datetime":
                    cell.number_format = "dd/mm/yyyy hh:mm AM/PM"
                widths[i] = max(widths[i], 18 if kind == "datetime" else len(show(value, kind)))
        sheet.freeze_panes = "A2"
        _fit(sheet, widths)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- PDF


def _fonts():
    if "KB" not in pdfmetrics.getRegisteredFontNames():
        folder = settings.BASE_DIR / "assets" / "fonts"
        pdfmetrics.registerFont(TTFont("KB", str(folder / "DejaVuSans.ttf")))  # has the ₹ sign
        pdfmetrics.registerFont(TTFont("KB-Bold", str(folder / "DejaVuSans-Bold.ttf")))


def report_pdf(report):
    _fonts()
    brown = colors.HexColor("#" + BROWN)
    out = io.BytesIO()
    wide = any(len(p["columns"]) > 5 for p in report["sections"])
    page = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(out, pagesize=page, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title=report["title"])
    title = ParagraphStyle("t", fontName="KB-Bold", fontSize=16, leading=21, textColor=brown)
    heading = ParagraphStyle("h", fontName="KB-Bold", fontSize=11, leading=15, textColor=brown, spaceBefore=12, spaceAfter=5)
    small = ParagraphStyle("s", fontName="KB", fontSize=8.5, leading=12, textColor=colors.HexColor("#6B5444"))
    styles = {}
    for bold in (False, True):
        for right in (False, True):
            styles[bold, right] = ParagraphStyle(
                f"c{bold}{right}", fontName="KB-Bold" if bold else "KB", fontSize=8, leading=10.5, alignment=2 if right else 0)
    head_styles = {r: ParagraphStyle(f"hd{r}", parent=styles[True, r], textColor=colors.white) for r in (False, True)}

    story = [
        Paragraph(escape(m.BusinessProfile.load().name), small), Paragraph(escape(report["title"]), title),
        Paragraph(f"{report['from']:%d/%m/%Y} to {report['to']:%d/%m/%Y}", small),
    ]
    for part in report["sections"]:
        story.append(Paragraph(escape(part["title"]), heading))
        if part["note"]:
            story += [Paragraph(escape(part["note"]), small), Spacer(1, 4)]
        if not part["rows"]:
            story.append(Paragraph("No records in these dates.", small))
            continue
        cols = part["columns"]
        right = [c["type"] in ("money", "number", "percent") for c in cols]
        data = [[Paragraph(escape(c["label"]), head_styles[r]) for c, r in zip(cols, right)]]
        for row in part["rows"]:
            data.append([Paragraph(escape(show(row.get(c["key"]), c["type"])), styles[bool(row.get("strong")), r])
                         for c, r in zip(cols, right)])
        if part["totals"]:
            data.append([Paragraph("Total" if i == 0 else escape(show(part["totals"][c["key"]], c["type"])) if c["key"] in part["totals"] else "",
                                   styles[True, r]) for i, (c, r) in enumerate(zip(cols, right))])
        weights = [1.7 if c["type"] == "text" and i == 0 else 1.25 if c["type"] == "text" and c["key"] != "unit"
                   else 0.7 if c["key"] in ("unit", "bills") else 1.1 for i, c in enumerate(cols)]
        available = doc.width if len(cols) > 3 else min(doc.width, 125 * mm)
        table = Table(data, colWidths=[available * w / sum(weights) for w in weights], repeatRows=1, hAlign="LEFT")
        rules = [
            ("BACKGROUND", (0, 0), (-1, 0), brown), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#E4D3BC")),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if part["totals"]:
            rules.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#" + CREAM)))
        table.setStyle(TableStyle(rules))
        story.append(table)

    made = timezone.localtime().strftime("%d/%m/%Y %I:%M %p")

    def footer(canvas, _):
        canvas.setFont("KB", 7.5)
        canvas.setFillColor(colors.HexColor("#6B5444"))
        canvas.drawString(14 * mm, 9 * mm, f"Made on {made}")
        canvas.drawRightString(page[0] - 14 * mm, 9 * mm, f"Page {canvas.getPageNumber()}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


# ---------------------------------------------------------------- Backup and restore


def backup_models():
    from django.contrib.auth.models import User
    return [User, m.BusinessProfile, m.ProductCategory, m.Product, m.ProductAdjustment, m.Ingredient, m.Recipe,
            m.RecipeItem, m.ExpenseCategory, m.Expense, m.ProductionBatch, m.IngredientUsage, m.Wastage,
            m.BillCounter, m.Sale, m.SaleItem, m.CashAdjustment, m.DailyClosing, m.AuditLog]


def make_backup():
    """A zip with every record and photo. Restore with: manage.py restore_backup <file>"""
    out = tempfile.SpooledTemporaryFile(max_size=20 * 1024 * 1024)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive, transaction.atomic():
        objects = [o for model in backup_models() for o in model._base_manager.order_by("pk")]
        archive.writestr("data.json", serializers.serialize("json", objects))
        archive.writestr("about.json", json.dumps(
            {"app": "kathiyawadi-brothers", "version": 1, "made_at": timezone.now().isoformat()}))
        photos = [*m.Product.objects.exclude(image="").exclude(image=None).values_list("image", flat=True),
                  *m.Expense.objects.exclude(bill_image="").exclude(bill_image=None).values_list("bill_image", flat=True)]
        for name in photos:
            try:
                with default_storage.open(name) as photo:
                    archive.writestr(f"media/{name}", photo.read())
            except FileNotFoundError:
                continue  # the record is still worth backing up without its photo
    out.seek(0)
    return out


def _reset_sequences():
    """PostgreSQL doesn't notice ids saved from a backup, and would hand them out again."""
    statements = connection.ops.sequence_reset_sql(no_style(), backup_models())
    with connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)


def restore_backup(path):
    """Replace everything with the backup. All or nothing: any error leaves the data as it was."""
    with zipfile.ZipFile(path) as archive:
        if "about.json" not in archive.namelist() or json.loads(archive.read("about.json")).get("app") != "kathiyawadi-brothers":
            raise ValueError("This file is not a Kathiyawadi Brothers backup.")
        objects = list(serializers.deserialize("json", archive.read("data.json").decode()))
        with transaction.atomic():
            for model in reversed(backup_models()):
                model._base_manager.all().delete()
            for obj in objects:
                obj.save()
            _reset_sequences()
        for entry in archive.namelist():
            name = entry.removeprefix("media/")
            if name != entry and PHOTO_NAME.fullmatch(name):
                if default_storage.exists(name):
                    default_storage.delete(name)
                default_storage.save(name, ContentFile(archive.read(entry)))
    return len(objects)

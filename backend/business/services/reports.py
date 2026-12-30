"""Reports as plain tables, so the screen, Excel and PDF all show exactly the same numbers.

A report is {title, sections: [{title, columns, rows, totals}]}.
A column is (key, heading, type) where type is text, date, money, number or percent.
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Sum

from ..models import CashAdjustment, DailyClosing, Expense, Ingredient, IngredientUsage, Wastage
from . import money
from .numbers import ZERO, month_start, rupees

METHOD = {"cash": "Cash", "upi": "UPI"}


def section(title, columns, rows, total_keys=(), note=""):
    totals = {k: sum((r[k] or 0 for r in rows), ZERO) for k in total_keys} if rows else {}
    return {
        "title": title, "note": note,
        "columns": [{"key": k, "label": label, "type": kind} for k, label, kind in columns],
        "rows": rows, "totals": totals,
    }


def _group(days, period):
    out = defaultdict(lambda: defaultdict(lambda: ZERO))
    for day, values in days.items():
        key = {"day": day, "week": day - timedelta(days=day.weekday()), "month": month_start(day)}[period]
        for name, value in values.items():
            out[key][name] += value
    return sorted(out.items())


def _period_label(key, period, start, end):
    if period == "day":
        return key.strftime("%d/%m/%Y")
    if period == "month":
        return key.strftime("%B %Y")
    first, last = max(key, start), min(key + timedelta(days=6), end)
    return f"{first:%d/%m/%Y} to {last:%d/%m/%Y}"


def sales_report(period):
    def build(start, end):
        rows = []
        for key, v in _group(money.by_day(start, end), period):
            if v["bills"]:
                rows.append({"period": _period_label(key, period, start, end), **{k: v[k] for k in (
                    "bills", "items", "gross", "discount", "sales", "cash_sales", "upi_sales")}})
        heading = {"day": "Date", "week": "Week", "month": "Month"}[period]
        return [section("Sales", [
            ("period", heading, "text"), ("bills", "Bills", "number"), ("items", "Items sold", "number"),
            ("gross", "Before discount", "money"), ("discount", "Discount", "money"), ("sales", "Sales", "money"),
            ("cash_sales", "Cash", "money"), ("upi_sales", "UPI", "money"),
        ], rows, ("bills", "items", "gross", "discount", "sales", "cash_sales", "upi_sales"))]
    return build


def _expense_categories(start, end):
    kinds = {"stock": "Stock purchase", "operating": "Running cost", "personal": "Personal"}
    rows = [
        {"category": r["category__name"], "kind": kinds[r["kind"]], "entries": r["n"], "amount": r["t"]}
        for r in Expense.objects.filter(date__range=(start, end)).values("category__name", "kind")
        .annotate(n=Count("id"), t=Sum("amount")).order_by("kind", "-t")
    ]
    return section("By category", [
        ("category", "Category", "text"), ("kind", "Type", "text"), ("entries", "Entries", "number"),
        ("amount", "Amount", "money")], rows, ("entries", "amount"))


def expense_report(period):
    def build(start, end):
        rows = []
        for key, v in _group(money.by_day(start, end), period):
            if v["expenses"] or v["personal"]:
                rows.append({"period": _period_label(key, period, start, end), **{k: v[k] for k in (
                    "stock", "operating", "expenses", "personal", "cash_expenses", "upi_expenses")}})
        return [section("Expenses", [
            ("period", "Month" if period == "month" else "Date", "text"), ("stock", "Stock purchases", "money"),
            ("operating", "Running costs", "money"), ("expenses", "Business total", "money"),
            ("personal", "Personal", "money"), ("cash_expenses", "Paid by cash", "money"),
            ("upi_expenses", "Paid by UPI", "money"),
        ], rows, ("stock", "operating", "expenses", "personal", "cash_expenses", "upi_expenses")),
            _expense_categories(start, end)]
    return build


def product_report(start, end):
    rows = money.product_sales(start, end)
    part = section("Products", [
        ("name", "Product", "text"), ("quantity", "Sold", "number"), ("unit", "Unit", "text"),
        ("sales", "Sales", "money"), ("cost", "Cost of items", "money"), ("wastage", "Wastage", "money"),
        ("profit", "Profit", "money"), ("margin", "Margin", "percent"),
    ], rows, ("sales", "cost", "wastage", "profit"),
        note="Profit here is before running costs such as rent and gas.")
    if rows and part["totals"]["sales"]:
        part["totals"]["margin"] = rupees(part["totals"]["profit"] / part["totals"]["sales"] * 100)
    return [part]


def purchase_report(start, end):
    rows = [{
        "date": e.date, "ingredient": e.ingredient.name, "quantity": e.quantity, "unit": e.ingredient.unit,
        "price": rupees(e.amount / e.quantity), "amount": e.amount, "paid": METHOD[e.payment_method],
        "supplier": e.supplier or e.description,
    } for e in Expense.objects.filter(kind="stock", date__range=(start, end)).select_related("ingredient").order_by("date", "id")]
    stock = [{
        "ingredient": i.name, "stock": i.current_stock, "unit": i.unit, "cost": i.average_cost or i.purchase_price,
        "value": rupees(max(i.current_stock, ZERO) * (i.average_cost or i.purchase_price)),
        "status": "Low" if i.minimum_stock and i.current_stock <= i.minimum_stock else "",
    } for i in Ingredient.objects.filter(is_active=True) if i.current_stock or i.minimum_stock]
    return [
        section("Purchases", [
            ("date", "Date", "date"), ("ingredient", "Ingredient", "text"), ("quantity", "Quantity", "number"),
            ("unit", "Unit", "text"), ("price", "Price per unit", "money"), ("amount", "Amount", "money"),
            ("paid", "Paid by", "text"), ("supplier", "Supplier / note", "text")], rows, ("amount",)),
        section("Stock right now", [
            ("ingredient", "Ingredient", "text"), ("stock", "In stock", "number"), ("unit", "Unit", "text"),
            ("cost", "Average cost", "money"), ("value", "Value", "money"), ("status", "Alert", "text")],
            stock, ("value",)),
    ]


def wastage_report(start, end):
    rows = [{
        "date": w.date, "item": w.product.name, "type": "Product", "quantity": w.quantity, "unit": w.product.unit,
        "cost": w.cost, "reason": w.get_reason_display(), "note": w.note,
    } for w in Wastage.objects.filter(date__range=(start, end)).select_related("product")]
    rows += [{
        "date": u.date, "item": u.ingredient.name, "type": "Ingredient", "quantity": u.quantity,
        "unit": u.ingredient.unit, "cost": u.cost, "reason": "Spoiled", "note": u.note,
    } for u in IngredientUsage.objects.filter(date__range=(start, end), reason="spoiled").select_related("ingredient")]
    rows.sort(key=lambda r: (r["date"], r["item"]))
    return [section("Wastage", [
        ("date", "Date", "date"), ("item", "Item", "text"), ("type", "Type", "text"), ("quantity", "Quantity", "number"),
        ("unit", "Unit", "text"), ("cost", "Money lost", "money"), ("reason", "Reason", "text"), ("note", "Note", "text"),
    ], rows, ("cost",))]


def cash_report(start, end):
    days = money.by_day(start, end)
    moves = defaultdict(lambda: ZERO)
    for a in CashAdjustment.objects.filter(date__range=(start, end)):
        moves[a.date] += a.amount if a.direction == "added" else -a.amount
    rows = []
    for day in sorted(set(days) | set(moves)):
        v = days[day] if day in days else defaultdict(lambda: ZERO)
        if not any((v["cash_sales"], v["upi_sales"], v["cash_expenses"], v["upi_expenses"], moves[day])):
            continue
        rows.append({
            "date": day, "cash_sales": v["cash_sales"], "cash_expenses": v["cash_expenses"], "moves": moves[day],
            "cash_net": v["cash_sales"] - v["cash_expenses"] + moves[day],
            "upi_sales": v["upi_sales"], "upi_expenses": v["upi_expenses"],
            "upi_net": v["upi_sales"] - v["upi_expenses"],
        })
    closings = [{
        "date": c.date, "opening": c.opening_cash, "expected": c.expected_cash, "actual": c.actual_cash,
        "difference": c.difference, "note": c.note,
    } for c in DailyClosing.objects.filter(date__range=(start, end)).order_by("date")]
    keys = ("cash_sales", "cash_expenses", "moves", "cash_net", "upi_sales", "upi_expenses", "upi_net")
    return [
        section("Cash and UPI", [
            ("date", "Date", "date"), ("cash_sales", "Cash sales", "money"), ("cash_expenses", "Cash expenses", "money"),
            ("moves", "Cash added / taken", "money"), ("cash_net", "Net cash", "money"),
            ("upi_sales", "UPI sales", "money"), ("upi_expenses", "UPI expenses", "money"), ("upi_net", "Net UPI", "money"),
        ], rows, keys, note="Expenses here include stock purchases and personal spending, because that money left too."),
        section("Daily closings", [
            ("date", "Date", "date"), ("opening", "Opening cash", "money"), ("expected", "Expected", "money"),
            ("actual", "Counted", "money"), ("difference", "Difference", "money"), ("note", "Note", "text"),
        ], closings, ("difference",)),
    ]


def profit_report(start, end):
    t = money.profit_and_loss(start, end)
    line = lambda label, value, strong=False: {"line": label, "amount": value, "strong": strong}  # noqa: E731
    pl = [
        line("Total sales revenue", t["revenue"]), line("Less: cost of goods sold", -t["cogs"]),
        line("Gross profit", t["gross_profit"], True),
        line("Less: operating expenses", -t["operating_expenses"]), line("Less: wastage cost", -t["wastage_cost"]),
        line("Net profit", t["net_profit"], True),
    ]
    columns = [("line", "", "text"), ("amount", "Amount", "money")]
    statement = section("Profit and loss", columns, pl)
    statement["note"] = ("Profit margin: no sales in these dates." if t["profit_margin"] is None
                         else f"Profit margin: {t['profit_margin']}%")
    warnings = []
    if t["items_without_cost"]:
        warnings.append(f"{t['items_without_cost']} sold items have no cost saved, so profit looks higher than it is.")
    if t["items_with_estimated_cost"]:
        warnings.append(f"{t['items_with_estimated_cost']} sold items use an estimated cost until their production is entered.")
    statement["note"] = " ".join([statement["note"], *warnings])
    opex = [{"line": r["category__name"], "amount": r["t"]} for r in Expense.objects.filter(
        kind="operating", date__range=(start, end)).values("category__name").annotate(t=Sum("amount")).order_by("-t")]
    if t["samples_cost"]:
        opex.append({"line": "Ingredients used for samples / own use", "amount": t["samples_cost"]})
    cash = [
        line("Sales collected", t["revenue"]), line("Less: stock purchases", -t["stock_purchases"]),
        line("Less: running costs paid", -(t["operating_expenses"] - t["samples_cost"])),
        line("Less: personal spending", -t["personal_expenses"]),
        line("Money left from these dates", t["money_left"], True),
    ]
    return [
        statement, section("Operating expenses", columns, opex, ("amount",)),
        section("Money in and out (not the same as profit)", columns, cash,
                note="Stock you bought but have not used yet lowers your money, not your profit. "
                     "Personal spending lowers your money, not the profit of the business."),
    ]


REPORTS = {
    "daily-sales": ("Daily sales report", sales_report("day")),
    "weekly-sales": ("Weekly sales report", sales_report("week")),
    "monthly-sales": ("Monthly sales report", sales_report("month")),
    "daily-expenses": ("Daily expense report", expense_report("day")),
    "monthly-expenses": ("Monthly expense report", expense_report("month")),
    "product-profit": ("Product-wise profit report", product_report),
    "purchases": ("Inventory purchase report", purchase_report),
    "wastage": ("Wastage report", wastage_report),
    "cash-upi": ("Cash and UPI report", cash_report),
    "profit-loss": ("Profit and loss report", profit_report),
}


def build(key, start, end):
    title, maker = REPORTS[key]
    return {"key": key, "title": title, "from": start, "to": end, "sections": maker(start, end)}

"""Profit and cash. These two are different on purpose.

Profit  = sales - cost of the items sold - running costs - wastage.
Cash    = what physically moved in and out, including stock bought but not used yet.
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Q, Sum

from ..models import (
    CashAdjustment, DailyClosing, Expense, IngredientUsage, Ingredient, Product, Sale, SaleItem, Wastage,
)
from .numbers import ZERO, rupees


def _total(queryset, field):
    return queryset.aggregate(t=Sum(field))["t"] or ZERO


def profit_and_loss(start, end):
    span = {"date__range": (start, end)}
    sales = Sale.objects.filter(status=Sale.ACTIVE, business_date__range=(start, end))
    head = sales.aggregate(
        revenue=Sum("total"), discount=Sum("discount"), orders=Count("id"),
        cash=Sum("total", filter=Q(payment_method="cash")),
        upi=Sum("total", filter=Q(payment_method="upi")),
    )
    items = SaleItem.objects.filter(sale__status=Sale.ACTIVE, sale__business_date__range=(start, end))
    revenue = head["revenue"] or ZERO
    cogs = _total(items, "cost")
    spent = Expense.objects.filter(**span).aggregate(
        operating=Sum("amount", filter=Q(kind="operating")),
        stock=Sum("amount", filter=Q(kind="stock")),
        personal=Sum("amount", filter=Q(kind="personal")),
        cash=Sum("amount", filter=Q(payment_method="cash")),
        upi=Sum("amount", filter=Q(payment_method="upi")),
    )
    usage = IngredientUsage.objects.filter(**span)
    samples = _total(usage.filter(reason=IngredientUsage.SAMPLES), "cost")
    operating = (spent["operating"] or ZERO) + samples
    product_waste = _total(Wastage.objects.filter(**span), "cost")
    ingredient_waste = _total(usage.filter(reason=IngredientUsage.SPOILED), "cost")
    wastage = product_waste + ingredient_waste
    gross = revenue - cogs
    net = gross - operating - wastage
    stock_bought, personal = spent["stock"] or ZERO, spent["personal"] or ZERO
    missing = items.filter(unit_cost=0).aggregate(n=Count("id"), q=Sum("quantity"))
    return {
        "revenue": revenue, "discount": head["discount"] or ZERO, "orders": head["orders"],
        "cash_sales": head["cash"] or ZERO, "upi_sales": head["upi"] or ZERO,
        "cogs": cogs, "gross_profit": gross,
        "operating_expenses": operating, "samples_cost": samples,
        "wastage_cost": wastage, "product_wastage": product_waste, "ingredient_wastage": ingredient_waste,
        "net_profit": net,
        "profit_margin": rupees(net / revenue * 100) if revenue else None,
        "stock_purchases": stock_bought, "personal_expenses": personal,
        # Everything paid out for the business, stock included. Personal spending is separate.
        "business_expenses": (spent["operating"] or ZERO) + stock_bought,
        "cash_expenses": spent["cash"] or ZERO, "upi_expenses": spent["upi"] or ZERO,
        "money_left": revenue - (spent["operating"] or ZERO) - stock_bought - personal,
        "items_without_cost": missing["n"],
        "items_with_estimated_cost": items.filter(cost_is_estimated=True).exclude(unit_cost=0).count(),
    }


def by_day(start, end):
    """Every figure per day, in a handful of grouped queries."""
    days = defaultdict(lambda: defaultdict(lambda: ZERO))

    def add(rows, key):
        for day, value in rows:
            days[day][key] += value or 0

    sales = Sale.objects.filter(status=Sale.ACTIVE, business_date__range=(start, end)).order_by()
    for row in sales.values("business_date", "payment_method").annotate(
        t=Sum("total"), s=Sum("subtotal"), d=Sum("discount"), n=Count("id")
    ):
        day = days[row["business_date"]]
        day["sales"] += row["t"]
        day["gross"] += row["s"]
        day["discount"] += row["d"]
        day["bills"] += row["n"]
        day[f"{row['payment_method']}_sales"] += row["t"]
    items = SaleItem.objects.filter(sale__status=Sale.ACTIVE, sale__business_date__range=(start, end)).order_by()
    for row in items.values("sale__business_date").annotate(c=Sum("cost"), q=Sum("quantity")):
        days[row["sale__business_date"]]["cogs"] += row["c"]
        days[row["sale__business_date"]]["items"] += row["q"]
    span = {"date__range": (start, end)}
    for row in Expense.objects.filter(**span).order_by().values("date", "kind", "payment_method").annotate(t=Sum("amount")):
        day = days[row["date"]]
        day[row["kind"]] += row["t"]
        day[f"{row['payment_method']}_expenses"] += row["t"]
    add(Wastage.objects.filter(**span).order_by().values_list("date").annotate(Sum("cost")), "wastage")
    usage = IngredientUsage.objects.filter(**span).order_by()
    add(usage.filter(reason="spoiled").values_list("date").annotate(Sum("cost")), "wastage")
    add(usage.filter(reason="samples").values_list("date").annotate(Sum("cost")), "samples")
    for day in days.values():
        day["expenses"] = day["operating"] + day["stock"]
        day["profit"] = day["sales"] - day["cogs"] - day["operating"] - day["samples"] - day["wastage"]
    return days


def product_sales(start, end):
    items = SaleItem.objects.filter(sale__status=Sale.ACTIVE, sale__business_date__range=(start, end)).order_by()
    sold = {r["product_id"]: r for r in items.values("product_id").annotate(
        quantity=Sum("quantity"), sales=Sum("net_total"), cost=Sum("cost"))}
    wasted = dict(Wastage.objects.filter(date__range=(start, end)).order_by()
                  .values_list("product_id").annotate(Sum("cost")))
    rows = []
    for p in Product.objects.filter(pk__in=set(sold) | set(wasted)).select_related("category"):
        s = sold.get(p.pk, {"quantity": ZERO, "sales": ZERO, "cost": ZERO})
        profit = s["sales"] - s["cost"] - wasted.get(p.pk, ZERO)
        rows.append({
            "product": p.pk, "name": p.name, "category": p.category.name, "unit": p.unit,
            "quantity": s["quantity"], "sales": s["sales"], "cost": s["cost"],
            "wastage": wasted.get(p.pk, ZERO), "profit": profit,
            "margin": rupees(profit / s["sales"] * 100) if s["sales"] else None,
        })
    return sorted(rows, key=lambda r: (-r["sales"], r["name"]))


def stock_value():
    raw = sum((max(i.current_stock, ZERO) * (i.average_cost or i.purchase_price)
               for i in Ingredient.objects.all()), ZERO)
    ready = sum((max(p.available_quantity, ZERO) * (p.average_cost or p.production_cost)
                 for p in Product.objects.filter(is_deleted=False)), ZERO)
    return {"ingredients": rupees(raw), "products": rupees(ready), "total": rupees(raw + ready)}


def adjustments_total(start, end):
    rows = dict(CashAdjustment.objects.filter(date__range=(start, end)).order_by()
                .values_list("direction").annotate(Sum("amount")))
    return rows.get("added", ZERO) - rows.get("withdrawn", ZERO)


def opening_cash(day):
    """Carry the drawer forward from the last closing, plus any unclosed days since."""
    last = DailyClosing.objects.filter(date__lt=day).order_by("-date").first()
    if not last:
        return {"amount": ZERO, "from": None, "skipped_days": 0}
    amount, start, end = last.actual_cash, last.date + timedelta(days=1), day - timedelta(days=1)
    moved = 0
    if start <= end:
        totals = profit_and_loss(start, end)
        amount += totals["cash_sales"] - totals["cash_expenses"] + adjustments_total(start, end)
        moved = len(by_day(start, end))
    return {"amount": max(amount, ZERO), "from": last.date, "skipped_days": moved}


def closing_figures(day, opening):
    t = profit_and_loss(day, day)
    adjustments = adjustments_total(day, day)
    return {
        "opening_cash": opening, "cash_sales": t["cash_sales"], "upi_sales": t["upi_sales"],
        "cash_expenses": t["cash_expenses"], "upi_expenses": t["upi_expenses"],
        "adjustments": adjustments,
        "expected_cash": opening + t["cash_sales"] - t["cash_expenses"] + adjustments,
    }

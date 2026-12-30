"""Stock and average cost, always rebuilt from the saved records.

Weighted average cost: every time stock comes in, the average is re-mixed. Stock going
out (used, sold, wasted) leaves the average alone. Records are read by date, and within a
day in the order they were entered.
"""
from django.db.models import F, Sum
from django.db.models.functions import Coalesce

from ..models import (
    Expense, Ingredient, IngredientUsage, Product, ProductAdjustment,
    ProductionBatch, Sale, SaleItem, Wastage,
)
from .numbers import ZERO, cost4, rupees


def _replay(events, stock, average, fallback=ZERO):
    """events: (date, entered_at, quantity in or -out, cost of what came in or None)."""
    for _, _, qty, cost in sorted(events, key=lambda e: (e[0], e[1])):
        if qty > 0 and cost != "keep":
            if cost is None:  # opening stock or count correction: value it at the known cost
                cost = qty * (average or fallback)
            base = max(stock, ZERO)
            average = (base * average + cost) / (base + qty)
        stock += qty
    return stock, cost4(average)


def refresh_ingredient(ingredient_id):
    ing = Ingredient.objects.select_for_update().get(pk=ingredient_id)
    events = list(Expense.objects.filter(ingredient=ing, kind="stock").values_list(
        "date", "created_at", "quantity", "amount"))
    used = IngredientUsage.objects.filter(ingredient=ing).order_by().annotate(
        entered=Coalesce("batch__created_at", "created_at"))
    events += [(day, at, -qty, "keep") for day, at, qty in used.values_list("date", "entered", "quantity")]
    ing.current_stock, ing.average_cost = _replay(events, ing.opening_stock, ing.opening_cost)
    ing.save(update_fields=["current_stock", "average_cost", "updated_at"])
    return ing


def ingredient_cost(ing):
    """What one unit of this ingredient costs when it is used now."""
    return ing.average_cost or ing.purchase_price


def refresh_product(product_id, average=True):
    """Selling never changes the average cost, so sales skip that slower part."""
    product = Product.objects.select_for_update().get(pk=product_id)
    sold = SaleItem.objects.filter(product=product, sale__status=Sale.ACTIVE).order_by()
    if average:
        events = [(*row, None) for row in ProductAdjustment.objects.filter(product=product).values_list(
            "date", "created_at", "quantity")]
        events += ProductionBatch.objects.filter(product=product).order_by().values_list(
            "date", "created_at", "quantity", "total_cost")
        events += Wastage.objects.filter(product=product).order_by().values_list(
            "date", "created_at", -F("quantity"), "cost")
        events += sold.values_list("sale__business_date", "sale__created_at", -F("quantity"), "cost")
        product.available_quantity, product.average_cost = _replay(events, ZERO, ZERO, product.production_cost)
    else:
        def total(queryset):
            return queryset.aggregate(t=Sum("quantity"))["t"] or ZERO
        product.available_quantity = (
            total(ProductionBatch.objects.filter(product=product))
            + total(ProductAdjustment.objects.filter(product=product))
            - total(sold) - total(Wastage.objects.filter(product=product))
        )
    product.save(update_fields=["available_quantity", "average_cost", "updated_at"])
    return product


def cost_for_sale(product, qty):
    """(unit cost, is_estimated) for selling qty now.

    If there is not enough recorded stock, the production entry is still missing, so the
    cost is an estimate that settle_estimates() replaces later.
    """
    known = product.average_cost or product.production_cost
    return known, product.available_quantity < qty


def settle_estimates(batch):
    """Give items sold before this batch was entered their real cost."""
    left = batch.quantity
    items = SaleItem.objects.filter(
        product=batch.product, cost_is_estimated=True, sale__status=Sale.ACTIVE
    ).order_by("sale__sold_at", "id")
    for item in items:
        if left <= 0:
            break
        item.unit_cost = batch.unit_cost
        item.cost = rupees(item.quantity * batch.unit_cost)
        item.cost_is_estimated = False
        item.save(update_fields=["unit_cost", "cost", "cost_is_estimated"])
        left -= item.quantity


def recipe_cost(recipe):
    """Batch cost at each ingredient's latest purchase price (for planning ahead)."""
    lines, total = [], ZERO
    for row in recipe.items.select_related("ingredient"):
        price = row.ingredient.purchase_price or row.ingredient.average_cost
        cost = row.quantity * price
        total += cost
        lines.append({
            "ingredient": row.ingredient_id, "ingredient_name": row.ingredient.name,
            "unit": row.ingredient.unit, "quantity": row.quantity,
            "price": price, "cost": rupees(cost),
        })
    return {"lines": lines, "batch_cost": rupees(total), "unit_cost": cost4(total / recipe.batch_yield)}

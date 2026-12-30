from django.db import transaction
from django.db.models import F, Sum
from rest_framework.exceptions import ValidationError

from ..models import (
    Ingredient, IngredientUsage, Product, ProductAdjustment, ProductionBatch, Sale, SaleItem, Wastage,
)
from .numbers import ZERO, cost4, rupees
from .stock import ingredient_cost, refresh_ingredient, refresh_product, settle_estimates


def suggested_ingredients(product, qty):
    """Scale the recipe to the quantity being made."""
    recipe = getattr(product, "recipe", None)
    if not recipe:
        return []
    factor = qty / recipe.batch_yield
    return [
        {"ingredient": row.ingredient, "quantity": (row.quantity * factor).quantize(row.quantity)}
        for row in recipe.items.select_related("ingredient")
    ]


def preview(product, qty):
    lines, total = [], ZERO
    for row in suggested_ingredients(product, qty):
        ing = row["ingredient"]
        price = ingredient_cost(ing)
        total += row["quantity"] * price
        lines.append({
            "ingredient": ing.pk, "ingredient_name": ing.name, "unit": ing.unit,
            "quantity": row["quantity"], "in_stock": ing.current_stock, "price": price,
            "cost": rupees(row["quantity"] * price),
        })
    has_recipe = bool(lines)
    if not has_recipe:
        total = qty * product.production_cost
    return {"has_recipe": has_recipe, "lines": lines, "total_cost": rupees(total),
            "unit_cost": cost4(total / qty)}


@transaction.atomic
def save_batch(user, data, batch=None):
    old_costs, touched = {}, set()
    old_product = None
    if batch:
        batch = ProductionBatch.objects.select_for_update().get(pk=batch.pk)
        old_product = batch.product_id
        for usage in batch.usages.all():
            old_costs[usage.ingredient_id] = usage.unit_cost
            touched.add(usage.ingredient_id)
        batch.usages.all().delete()
        for pk in sorted(touched):
            refresh_ingredient(pk)
    else:
        batch = ProductionBatch(created_by=user, client_key=data.get("client_key"))

    product, qty = data["product"], data["quantity"]
    batch.product, batch.date, batch.quantity = product, data["date"], qty
    batch.note = data.get("note", "")

    rows = data.get("ingredients")
    if rows is None:
        rows = suggested_ingredients(product, qty)
    ids = [r["ingredient"].pk for r in rows]
    if len(set(ids)) != len(ids):
        raise ValidationError({"ingredients": "An ingredient is listed twice."})
    locked = {i.pk: i for i in Ingredient.objects.select_for_update().filter(pk__in=ids).order_by("pk")}
    short = [
        f"{locked[r['ingredient'].pk].name} (need {r['quantity'].normalize():f}, "
        f"have {locked[r['ingredient'].pk].current_stock.normalize():f} {locked[r['ingredient'].pk].unit})"
        for r in rows if locked[r["ingredient"].pk].current_stock < r["quantity"]
    ]
    if short and not data.get("allow_shortage"):
        raise ValidationError({"shortage": "Not enough in stock: " + ", ".join(short)})

    usages, total = [], ZERO
    for row in rows:
        ing = locked[row["ingredient"].pk]
        price = old_costs.get(ing.pk) or ingredient_cost(ing)
        cost = rupees(row["quantity"] * price)
        total += cost
        usages.append(IngredientUsage(
            ingredient=ing, date=batch.date, quantity=row["quantity"], unit_cost=price, cost=cost,
            reason=IngredientUsage.PRODUCTION, created_by=user,
        ))
    if not rows:
        typed = data.get("total_cost")
        total = rupees(qty * product.production_cost if typed is None else typed)
    batch.total_cost, batch.unit_cost = rupees(total), cost4(total / qty)
    batch.save()
    for usage in usages:
        usage.batch = batch
    IngredientUsage.objects.bulk_create(usages)
    for pk in sorted(touched | set(ids)):
        refresh_ingredient(pk)
    if product.production_cost == 0 and batch.unit_cost > 0:
        Product.objects.filter(pk=product.pk).update(production_cost=batch.unit_cost)
    settle_estimates(batch)
    for pk in sorted({product.pk, old_product or product.pk}):
        refresh_product(pk)
    return batch


@transaction.atomic
def delete_batch(batch):
    ids = list(batch.usages.values_list("ingredient_id", flat=True))
    product_id = batch.product_id
    batch.delete()
    for pk in sorted(ids):
        refresh_ingredient(pk)
    refresh_product(product_id)


@transaction.atomic
def save_wastage(user, data, wastage=None):
    if wastage:
        old_product, old_cost = wastage.product_id, wastage.unit_cost
    else:
        wastage = Wastage(created_by=user, client_key=data.get("client_key"))
        old_product, old_cost = None, None
    product = Product.objects.select_for_update().get(pk=data["product"].pk)
    room = product.available_quantity + (wastage.quantity if old_product == product.pk else ZERO)
    if data["quantity"] > room:
        raise ValidationError({
            "quantity": f"Only {max(room, ZERO).normalize():f} {product.unit} of {product.name} in stock. "
                        "Record its production first."
        })
    wastage.product, wastage.date, wastage.quantity = product, data["date"], data["quantity"]
    wastage.reason, wastage.note = data["reason"], data.get("note", "")
    if old_product == product.pk:
        wastage.unit_cost = old_cost
    else:
        wastage.unit_cost = product.average_cost or product.production_cost
    wastage.cost = rupees(wastage.quantity * wastage.unit_cost)
    wastage.save()
    for pk in sorted({product.pk, old_product or product.pk}):
        refresh_product(pk)
    return wastage


@transaction.atomic
def delete_wastage(wastage):
    product_id = wastage.product_id
    wastage.delete()
    refresh_product(product_id)


def day_sheet(day):
    """For one day, per product: brought forward, made, sold, wasted and left."""
    def sums(queryset, date_field, field="quantity"):
        before, on = {}, {}
        rows = queryset.values("product_id", d=F(date_field)).annotate(q=Sum(field)).order_by()
        for row in rows:
            target = on if row["d"] == day else before if row["d"] < day else None
            if target is not None:
                target[row["product_id"]] = target.get(row["product_id"], ZERO) + row["q"]
        return before, on

    made0, made = sums(ProductionBatch.objects, "date")
    adj0, adj = sums(ProductAdjustment.objects, "date")
    sold0, sold = sums(SaleItem.objects.filter(sale__status=Sale.ACTIVE), "sale__business_date")
    waste0, waste = sums(Wastage.objects, "date")
    cost = dict(ProductionBatch.objects.filter(date=day).values_list("product_id").annotate(c=Sum("total_cost")).order_by())
    waste_cost = dict(Wastage.objects.filter(date=day).values_list("product_id").annotate(c=Sum("cost")).order_by())

    rows = []
    for p in Product.objects.select_related("category"):
        g = lambda source: source.get(p.pk, ZERO)  # noqa: E731
        opening = g(made0) + g(adj0) - g(sold0) - g(waste0)
        moved = any(g(s) for s in (made, adj, sold, waste))
        if not moved and opening == 0:
            continue
        rows.append({
            "product": p.pk, "product_name": p.name, "unit": p.unit, "opening": opening,
            "prepared": g(made), "corrected": g(adj), "sold": g(sold), "wasted": g(waste),
            "unsold": opening + g(made) + g(adj) - g(sold) - g(waste),
            "production_cost": g(cost), "wastage_cost": g(waste_cost),
        })
    return rows

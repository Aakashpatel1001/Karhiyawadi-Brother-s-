from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from ..models import BillCounter, BusinessProfile, Product, Sale, SaleItem
from .numbers import ZERO, rupees
from .stock import cost_for_sale, refresh_product


def _next_bill_number(day):
    BillCounter.objects.get_or_create(date=day)
    counter = BillCounter.objects.select_for_update().get(date=day)
    counter.last += 1
    counter.save(update_fields=["last"])
    return f"KB-{day:%Y%m%d}-{counter.last:03d}"


def _price_lines(lines, old_items):
    """Work out price and cost for each line. Products already on the bill keep theirs."""
    ids = [line["product"].pk for line in lines]
    if len(set(ids)) != len(ids):
        raise ValidationError({"items": "The same product is on this bill twice. Change its quantity instead."})
    locked = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=ids).order_by("pk")}
    block = BusinessProfile.load().block_oversell
    result = []
    for line in lines:
        product, qty = locked[line["product"].pk], line["quantity"]
        old = old_items.get(product.pk)
        if old:
            price, unit_cost, estimated = old.unit_price, old.unit_cost, old.cost_is_estimated
        else:
            if product.is_deleted or not product.is_active:
                raise ValidationError({"items": f"{product.name} is switched off. Turn it on in Products first."})
            if product.selling_price <= 0:
                raise ValidationError({"items": f"Set a selling price for {product.name} first."})
            price = product.selling_price
            unit_cost, estimated = cost_for_sale(product, qty)
        if block and product.available_quantity < qty:
            raise ValidationError(
                {"items": f"Only {product.available_quantity:f} {product.unit} of {product.name} left."}
            )
        result.append(SaleItem(
            product=product, product_name=old.product_name if old else product.name, unit=product.unit,
            quantity=qty, unit_price=price, line_total=rupees(qty * price),
            unit_cost=unit_cost, cost=rupees(qty * unit_cost), cost_is_estimated=estimated,
        ))
    return result


def _share_discount(items, discount, subtotal):
    left = discount
    for index, item in enumerate(items):
        last = index == len(items) - 1
        share = left if last else rupees(discount * item.line_total / subtotal)
        item.net_total = item.line_total - share
        left -= share


def _apply(sale, data, old_items):
    items = _price_lines(data["items"], old_items)
    subtotal = sum((i.line_total for i in items), ZERO)
    discount = rupees(data.get("discount") or 0)
    if discount > subtotal:
        raise ValidationError({"discount": f"Discount cannot be more than the bill amount (₹{subtotal})."})
    _share_discount(items, discount, subtotal)
    sale.subtotal, sale.discount, sale.total = subtotal, discount, subtotal - discount
    sale.payment_method = data["payment_method"]
    sale.note = data.get("note", sale.note)
    return items


@transaction.atomic
def create_sale(user, data):
    sold_at = data.get("sold_at") or timezone.now()
    day = timezone.localtime(sold_at).date()
    sale = Sale(sold_at=sold_at, business_date=day, created_by=user, client_key=data.get("client_key"))
    sale.bill_number = _next_bill_number(day)
    items = _apply(sale, data, {})
    sale.save()
    _attach(sale, items)
    return sale


def _attach(sale, items):
    for item in items:
        item.sale = sale
    SaleItem.objects.bulk_create(items)
    for item in items:
        refresh_product(item.product_id, average=False)


@transaction.atomic
def update_sale(sale, data):
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    if sale.status == Sale.CANCELLED:
        raise ValidationError("This bill is cancelled, so it can't be edited.")
    old_items = {i.product_id: i for i in sale.items.all()}
    sale.items.all().delete()
    for pid in sorted(old_items):  # put the old quantities back before pricing the new ones
        refresh_product(pid, average=False)
    if data.get("sold_at"):
        sale.sold_at = data["sold_at"]
        sale.business_date = timezone.localtime(sale.sold_at).date()
    items = _apply(sale, data, old_items)
    sale.save()
    _attach(sale, items)
    return sale


@transaction.atomic
def cancel_sale(sale, reason):
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    if sale.status == Sale.CANCELLED:
        raise ValidationError("This bill is already cancelled.")
    sale.status, sale.cancel_reason, sale.cancelled_at = Sale.CANCELLED, reason, timezone.now()
    sale.save(update_fields=["status", "cancel_reason", "cancelled_at", "updated_at"])
    for pid in sorted(sale.items.values_list("product_id", flat=True)):
        refresh_product(pid, average=False)
    return sale


@transaction.atomic
def fill_missing_costs():
    """Use each product's cost today for old sale items that were saved with no cost at all."""
    count = 0
    for item in SaleItem.objects.filter(unit_cost=0, sale__status=Sale.ACTIVE).select_related("product"):
        known = item.product.average_cost or item.product.production_cost
        if known > 0:
            item.unit_cost, item.cost = known, rupees(item.quantity * known)
            item.save(update_fields=["unit_cost", "cost"])
            count += 1
    return count

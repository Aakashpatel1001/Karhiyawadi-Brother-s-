"""Database design.

Rules the tables are built around:

* Every rupee that leaves the business is one ``Expense`` row. Buying raw material is an
  Expense that also points to an ``Ingredient``, so a purchase can never be counted twice.
* ``SaleItem`` keeps its own copy of the price and the cost, so later price changes
  never alter an old bill.
* Current stock and average cost are always recalculated from the records
  (see services/stock.py), never typed over.
"""
import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

ZERO = Decimal("0")
PAYMENT_METHODS = [("cash", "Cash"), ("upi", "UPI")]


def money(**kw):
    return models.DecimalField(max_digits=12, decimal_places=2, **kw)


def quantity(**kw):
    return models.DecimalField(max_digits=12, decimal_places=3, **kw)


def unit_cost(**kw):
    return models.DecimalField(max_digits=14, decimal_places=4, **kw)


POSITIVE = [MinValueValidator(Decimal("0.001"))]
POSITIVE_MONEY = [MinValueValidator(Decimal("0.01"))]
NOT_NEGATIVE = [MinValueValidator(ZERO)]


def product_image_path(instance, filename):
    return f"products/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


def bill_image_path(instance, filename):
    return f"bills/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Recorded(TimeStamped):
    """A transaction. client_key stops a double tap from saving the same entry twice."""

    client_key = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        abstract = True


class BusinessProfile(models.Model):
    name = models.CharField(max_length=120, default="Kathiyawadi Brothers")
    instagram = models.CharField(max_length=80, blank=True, default="@kathiyawadi.brothers")
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)
    block_oversell = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


# ---------------------------------------------------------------- Products


class ProductCategory(models.Model):
    name = models.CharField(max_length=80, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(TimeStamped):
    name = models.CharField(max_length=120)
    category = models.ForeignKey(ProductCategory, on_delete=models.PROTECT, related_name="products")
    selling_price = money(default=ZERO, validators=NOT_NEGATIVE)
    production_cost = unit_cost(default=ZERO, validators=NOT_NEGATIVE)
    unit = models.CharField(max_length=20, default="cup")
    image = models.ImageField(upload_to=product_image_path, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)
    # Calculated by services.stock.refresh_product
    available_quantity = quantity(default=ZERO, editable=False)
    average_cost = unit_cost(default=ZERO, editable=False)

    class Meta:
        ordering = ["category__name", "id"]

    def __str__(self):
        return self.name


class ProductAdjustment(Recorded):
    """Opening stock or a count correction made from the product form."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="adjustments")
    date = models.DateField(db_index=True)
    quantity = quantity()
    note = models.CharField(max_length=255, blank=True)


# ---------------------------------------------------------------- Ingredients and recipes


class Ingredient(TimeStamped):
    name = models.CharField(max_length=100, unique=True)
    unit = models.CharField(max_length=20, default="kg")
    opening_stock = quantity(default=ZERO, validators=NOT_NEGATIVE)
    opening_cost = unit_cost(default=ZERO, validators=NOT_NEGATIVE)
    purchase_price = unit_cost(default=ZERO, validators=NOT_NEGATIVE)
    minimum_stock = quantity(default=ZERO, validators=NOT_NEGATIVE)
    is_active = models.BooleanField(default=True)
    # Calculated by services.stock.refresh_ingredient
    current_stock = quantity(default=ZERO, editable=False)
    average_cost = unit_cost(default=ZERO, editable=False)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class Recipe(TimeStamped):
    product = models.OneToOneField(Product, on_delete=models.CASCADE, related_name="recipe")
    batch_yield = quantity(validators=POSITIVE)
    note = models.CharField(max_length=255, blank=True)


class RecipeItem(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="items")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="recipe_items")
    quantity = quantity(validators=POSITIVE)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["recipe", "ingredient"], name="one_row_per_ingredient")
        ]


# ---------------------------------------------------------------- Expenses (including purchases)


class ExpenseCategory(models.Model):
    STOCK, OPERATING, PERSONAL = "stock", "operating", "personal"
    KINDS = [
        (STOCK, "Ingredients"),
        (OPERATING, "Other expenses"),
        (PERSONAL, "Personal (not business)"),
    ]
    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=12, choices=KINDS, default=OPERATING)
    ingredient = models.OneToOneField(
        Ingredient, null=True, blank=True, on_delete=models.CASCADE, related_name="category"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class Expense(Recorded):
    date = models.DateField(db_index=True)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    kind = models.CharField(max_length=12, choices=ExpenseCategory.KINDS, db_index=True)
    ingredient = models.ForeignKey(
        Ingredient, null=True, blank=True, on_delete=models.PROTECT, related_name="purchases"
    )
    description = models.CharField(max_length=255, blank=True)
    amount = money(validators=POSITIVE_MONEY)
    quantity = quantity(null=True, blank=True, validators=POSITIVE)
    supplier = models.CharField(max_length=120, blank=True)
    payment_method = models.CharField(max_length=4, choices=PAYMENT_METHODS)
    bill_image = models.ImageField(upload_to=bill_image_path, null=True, blank=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                name="stock_purchase_has_ingredient_and_quantity",
                condition=~models.Q(kind="stock")
                | models.Q(ingredient__isnull=False, quantity__isnull=False),
            )
        ]


# ---------------------------------------------------------------- Production and wastage


class ProductionBatch(Recorded):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="batches")
    date = models.DateField(db_index=True)
    quantity = quantity(validators=POSITIVE)
    total_cost = money(default=ZERO)
    unit_cost = unit_cost(default=ZERO)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]


class IngredientUsage(Recorded):
    PRODUCTION, COOKING, SPOILED, SAMPLES, CORRECTION = (
        "production", "cooking", "spoiled", "samples", "correction",
    )
    REASONS = [
        (PRODUCTION, "Production batch"),
        (COOKING, "Cooking without a recipe"),
        (SPOILED, "Spoiled / thrown away"),
        (SAMPLES, "Samples / own use"),
        (CORRECTION, "Stock count correction"),
    ]
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="usages")
    batch = models.ForeignKey(
        ProductionBatch, null=True, blank=True, on_delete=models.CASCADE, related_name="usages"
    )
    date = models.DateField(db_index=True)
    # Positive = stock used. A correction may be negative, which adds stock back.
    quantity = quantity()
    unit_cost = unit_cost(default=ZERO)
    cost = money(default=ZERO)
    reason = models.CharField(max_length=12, choices=REASONS)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]


class Wastage(Recorded):
    REASONS = [
        ("unsold", "Unsold, thrown away"),
        ("spoiled", "Spoiled"),
        ("damaged", "Dropped / damaged"),
        ("free", "Given free / tasting"),
        ("other", "Other"),
    ]
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="wastages")
    date = models.DateField(db_index=True)
    quantity = quantity(validators=POSITIVE)
    unit_cost = unit_cost(default=ZERO)
    cost = money(default=ZERO)
    reason = models.CharField(max_length=10, choices=REASONS, default="unsold")
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]


# ---------------------------------------------------------------- Sales


class BillCounter(models.Model):
    """One locked row per day gives every bill a unique number."""

    date = models.DateField(primary_key=True)
    last = models.PositiveIntegerField(default=0)


class Sale(Recorded):
    ACTIVE, CANCELLED = "active", "cancelled"
    bill_number = models.CharField(max_length=24, unique=True)
    sold_at = models.DateTimeField()
    business_date = models.DateField(db_index=True)  # sold_at in India time
    subtotal = money()
    discount = money(default=ZERO, validators=NOT_NEGATIVE)
    total = money()
    payment_method = models.CharField(max_length=4, choices=PAYMENT_METHODS)
    status = models.CharField(
        max_length=10, choices=[(ACTIVE, "Active"), (CANCELLED, "Cancelled")],
        default=ACTIVE, db_index=True,
    )
    note = models.CharField(max_length=255, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-sold_at", "-id"]


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="sale_items")
    product_name = models.CharField(max_length=120)
    unit = models.CharField(max_length=20)
    quantity = quantity(validators=POSITIVE)
    unit_price = money()                # price at the time of sale
    line_total = money()
    net_total = money()                 # line_total after its share of the discount
    unit_cost = unit_cost(default=ZERO)  # cost at the time of sale
    cost = money(default=ZERO)
    # True when sold before the production batch was entered; settled when it is.
    cost_is_estimated = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]


# ---------------------------------------------------------------- Cash


class CashAdjustment(Recorded):
    ADDED, WITHDRAWN = "added", "withdrawn"
    date = models.DateField(db_index=True)
    direction = models.CharField(
        max_length=10, choices=[(ADDED, "Cash added"), (WITHDRAWN, "Cash withdrawn")]
    )
    amount = money(validators=POSITIVE_MONEY)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]


class DailyClosing(TimeStamped):
    date = models.DateField(unique=True)
    opening_cash = money(default=ZERO, validators=NOT_NEGATIVE)
    cash_sales = money(default=ZERO)
    upi_sales = money(default=ZERO)
    cash_expenses = money(default=ZERO)
    upi_expenses = money(default=ZERO)
    adjustments = money(default=ZERO)
    expected_cash = money(default=ZERO)
    actual_cash = money(validators=NOT_NEGATIVE)
    difference = money(default=ZERO)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-date"]


class StoredFile(models.Model):
    """A photo kept in the database, for servers without a lasting disk (see storage.py)."""

    name = models.CharField(max_length=200, unique=True)
    content = models.BinaryField()
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


# ---------------------------------------------------------------- History


class AuditLog(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=20)
    entity = models.CharField(max_length=40, db_index=True)
    entity_id = models.CharField(max_length=40, blank=True, db_index=True)
    label = models.CharField(max_length=255, blank=True)
    changes = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

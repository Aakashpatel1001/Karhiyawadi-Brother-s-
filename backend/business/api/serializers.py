from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from ..models import (
    ZERO, AuditLog, BusinessProfile, CashAdjustment, DailyClosing, Expense, ExpenseCategory, Ingredient,
    IngredientUsage, Product, ProductCategory, ProductionBatch, Sale, SaleItem, Wastage,
)
from .common import not_future

IMAGE_TYPES = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def check_image(image):
    if image and hasattr(image, "image"):
        if image.size > settings.MAX_IMAGE_BYTES:
            raise serializers.ValidationError("The photo is larger than 4 MB. Choose a smaller one.")
        if image.image.format not in IMAGE_TYPES:
            raise serializers.ValidationError("Use a JPG, PNG or WebP photo.")
        image.name = "photo" + IMAGE_TYPES[image.image.format]
    return image


class PrivateImageField(serializers.ImageField):
    """Returns a site-relative link, so it works on any device and address."""

    def to_representation(self, value):
        return f"/media/{value.name}" if value else None


class KeyField(serializers.UUIDField):
    def __init__(self, **kw):
        super().__init__(required=False, allow_null=True, write_only=True, **kw)


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessProfile
        fields = ["name", "instagram", "phone", "address", "block_oversell"]


class ProductCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductCategory
        fields = ["id", "name"]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    image = PrivateImageField(required=False, allow_null=True)
    # Typing a quantity saves a stock correction for the difference.
    set_quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=ZERO, required=False, allow_null=True, write_only=True)
    has_recipe = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "name", "category", "category_name", "selling_price", "production_cost", "unit",
                  "image", "is_active", "available_quantity", "average_cost", "set_quantity", "has_recipe"]
        read_only_fields = ["available_quantity", "average_cost"]

    def get_has_recipe(self, obj):
        return hasattr(obj, "recipe")

    def validate_image(self, value):
        return check_image(value)

    def validate_name(self, value):
        clash = Product.objects.filter(name__iexact=value, is_deleted=False)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A product with this name already exists.")
        return value


class IngredientSerializer(serializers.ModelSerializer):
    purchased = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    used = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    is_low = serializers.SerializerMethodField()

    class Meta:
        model = Ingredient
        fields = ["id", "name", "unit", "opening_stock", "purchased", "used", "current_stock", "purchase_price",
                  "average_cost", "minimum_stock", "is_active", "is_low"]
        read_only_fields = ["current_stock", "average_cost"]

    def get_is_low(self, obj):
        return obj.is_active and obj.minimum_stock > 0 and obj.current_stock <= obj.minimum_stock

    def validate(self, data):
        unit = data.get("unit")
        if self.instance and unit and unit != self.instance.unit:
            if self.instance.purchases.exists() or self.instance.usages.exists():
                raise serializers.ValidationError(
                    {"unit": "This ingredient already has purchases or usage, so its unit can't change."})
        return data


class ExpenseCategorySerializer(serializers.ModelSerializer):
    unit = serializers.CharField(max_length=20, required=False, write_only=True)
    ingredient_unit = serializers.CharField(source="ingredient.unit", read_only=True, default=None)

    class Meta:
        model = ExpenseCategory
        fields = ["id", "name", "kind", "ingredient", "ingredient_unit", "is_active", "unit"]
        read_only_fields = ["ingredient"]

    def validate_kind(self, value):
        if self.instance and value != self.instance.kind:
            raise serializers.ValidationError("The type can't be changed. Add a new category instead.")
        return value


class ExpenseSerializer(serializers.ModelSerializer):
    client_key = KeyField()
    category = serializers.PrimaryKeyRelatedField(queryset=ExpenseCategory.objects.select_related("ingredient"))
    category_name = serializers.CharField(source="category.name", read_only=True)
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True, default=None)
    unit = serializers.CharField(source="ingredient.unit", read_only=True, default=None)
    unit_price = serializers.SerializerMethodField()
    bill_image = PrivateImageField(required=False, allow_null=True)

    class Meta:
        model = Expense
        fields = ["id", "client_key", "date", "category", "category_name", "kind", "ingredient", "ingredient_name",
                  "unit", "description", "amount", "quantity", "unit_price", "supplier", "payment_method",
                  "bill_image", "created_at"]
        read_only_fields = ["kind", "ingredient"]

    def get_unit_price(self, obj):
        return round(obj.amount / obj.quantity, 2) if obj.ingredient_id and obj.quantity else None

    def validate_date(self, value):
        return not_future(value)

    def validate_bill_image(self, value):
        return check_image(value)

    def validate(self, data):
        category = data.get("category") or self.instance.category
        qty = data["quantity"] if "quantity" in data else getattr(self.instance, "quantity", None)
        if category.kind == ExpenseCategory.STOCK and not qty:
            unit = category.ingredient.unit
            raise serializers.ValidationError(
                {"quantity": f"Enter how much {category.name} you bought ({unit}), so your stock stays right."})
        data["kind"], data["ingredient"] = category.kind, category.ingredient
        return data


class UsageSerializer(serializers.ModelSerializer):
    client_key = KeyField()
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    unit = serializers.CharField(source="ingredient.unit", read_only=True)
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)
    product_name = serializers.CharField(source="batch.product.name", read_only=True, default=None)

    class Meta:
        model = IngredientUsage
        fields = ["id", "client_key", "ingredient", "ingredient_name", "unit", "date", "quantity", "unit_cost",
                  "cost", "reason", "reason_label", "product_name", "note"]
        read_only_fields = ["unit_cost", "cost"]

    def validate_date(self, value):
        return not_future(value)

    def validate(self, data):
        reason = data.get("reason") or self.instance.reason
        qty = data["quantity"] if "quantity" in data else self.instance.quantity
        if reason == IngredientUsage.PRODUCTION:
            raise serializers.ValidationError({"reason": "Production usage is saved from the Production page."})
        if qty == 0 or (qty < 0 and reason != IngredientUsage.CORRECTION):
            raise serializers.ValidationError({"quantity": "Enter a quantity more than 0."})
        return data


class RecipeRowSerializer(serializers.Serializer):
    ingredient = serializers.PrimaryKeyRelatedField(queryset=Ingredient.objects.all())
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Enter a quantity more than 0.")
        return value


class RecipeSerializer(serializers.Serializer):
    batch_yield = serializers.DecimalField(max_digits=12, decimal_places=3)
    note = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    items = RecipeRowSerializer(many=True, allow_empty=False)

    validate_batch_yield = RecipeRowSerializer.validate_quantity

    def validate_items(self, rows):
        ids = [r["ingredient"].pk for r in rows]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("An ingredient is listed twice.")
        return rows


class BatchSerializer(serializers.ModelSerializer):
    client_key = KeyField()
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.filter(is_deleted=False))
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit = serializers.CharField(source="product.unit", read_only=True)
    ingredients = RecipeRowSerializer(many=True, required=False, allow_null=True, write_only=True)
    allow_shortage = serializers.BooleanField(required=False, default=False, write_only=True)
    typed_cost = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=ZERO, required=False, allow_null=True, write_only=True)
    used = serializers.SerializerMethodField()

    class Meta:
        model = ProductionBatch
        fields = ["id", "client_key", "product", "product_name", "unit", "date", "quantity", "total_cost",
                  "unit_cost", "note", "ingredients", "allow_shortage", "typed_cost", "used"]
        read_only_fields = ["total_cost", "unit_cost"]

    def get_used(self, obj):
        return [{"ingredient": u.ingredient_id, "ingredient_name": u.ingredient.name, "unit": u.ingredient.unit,
                 "quantity": u.quantity, "price": u.unit_cost, "cost": u.cost}
                for u in obj.usages.select_related("ingredient").order_by("id")]

    def validate_date(self, value):
        return not_future(value)


class WastageSerializer(serializers.ModelSerializer):
    client_key = KeyField()
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit = serializers.CharField(source="product.unit", read_only=True)
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)

    class Meta:
        model = Wastage
        fields = ["id", "client_key", "product", "product_name", "unit", "date", "quantity", "unit_cost", "cost",
                  "reason", "reason_label", "note"]
        read_only_fields = ["unit_cost", "cost"]

    def validate_date(self, value):
        return not_future(value)


class SaleItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaleItem
        fields = ["id", "product", "product_name", "unit", "quantity", "unit_price", "line_total", "net_total",
                  "unit_cost", "cost", "cost_is_estimated"]
        read_only_fields = ["product_name", "unit", "unit_price", "line_total", "net_total", "unit_cost", "cost",
                            "cost_is_estimated"]


class SaleSerializer(serializers.ModelSerializer):
    client_key = KeyField()
    items = SaleItemSerializer(many=True, allow_empty=False)
    sold_at = serializers.DateTimeField(required=False)

    class Meta:
        model = Sale
        fields = ["id", "client_key", "bill_number", "sold_at", "business_date", "items", "subtotal", "discount",
                  "total", "payment_method", "status", "note", "cancel_reason", "cancelled_at"]
        read_only_fields = ["bill_number", "business_date", "subtotal", "total", "status", "cancel_reason",
                            "cancelled_at"]
        extra_kwargs = {"discount": {"required": False}, "note": {"required": False}}

    def validate_sold_at(self, value):
        # A few minutes of slack, because a phone's clock may run slightly fast.
        if value and value > timezone.now() + timedelta(minutes=10):
            raise serializers.ValidationError("The sale time can't be in the future.")
        return value


class CashAdjustmentSerializer(serializers.ModelSerializer):
    client_key = KeyField()

    class Meta:
        model = CashAdjustment
        fields = ["id", "client_key", "date", "direction", "amount", "note"]

    def validate_date(self, value):
        return not_future(value)


class ClosingSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyClosing
        fields = ["id", "date", "opening_cash", "cash_sales", "upi_sales", "cash_expenses", "upi_expenses",
                  "adjustments", "expected_cash", "actual_cash", "difference", "note", "updated_at"]
        read_only_fields = ["cash_sales", "upi_sales", "cash_expenses", "upi_expenses", "adjustments",
                            "expected_cash", "difference"]
        extra_kwargs = {"date": {"validators": []}}  # saving the same day again updates it

    def validate_date(self, value):
        return not_future(value)


class AuditSerializer(serializers.ModelSerializer):
    user = serializers.CharField(source="user.username", default="", read_only=True)

    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "user", "action", "entity", "entity_id", "label", "changes"]

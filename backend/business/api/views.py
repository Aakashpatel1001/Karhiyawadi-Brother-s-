from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import (
    AuditLog, BusinessProfile, CashAdjustment, DailyClosing, Expense, ExpenseCategory, Ingredient,
    IngredientUsage, Product, ProductAdjustment, ProductCategory, ProductionBatch, Recipe, RecipeItem, Sale,
    SaleItem, Wastage,
)
from ..services import audit, money, production, sales, stock
from ..services.numbers import ZERO, add_months, cost4, days_between, month_start, rupees, today
from . import serializers as s
from .common import AuditedViewSet, date_range, parse_day


def positive_decimal(value, name):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValidationError({name: "Enter a number."})
    if not number.is_finite() or number <= 0 or number > 9_999_999:
        raise ValidationError({name: "Enter a quantity more than 0."})
    return number.quantize(Decimal("0.001"))


# ---------------------------------------------------------------- Products


class ProductCategoryViewSet(AuditedViewSet):
    entity = "Product category"
    queryset = ProductCategory.objects.all()
    serializer_class = s.ProductCategorySerializer
    pagination_class = None

    def do_delete(self, obj):
        if obj.products.filter(is_deleted=False).exists():
            raise ValidationError(f"Products still use {obj.name}. Move them to another category first.")
        obj.delete()


class ProductViewSet(AuditedViewSet):
    entity = "Product"
    queryset = Product.objects.filter(is_deleted=False).select_related("category", "recipe")
    serializer_class = s.ProductSerializer
    pagination_class = None

    def _set_quantity(self, product, wanted, note):
        if wanted is None:
            return
        difference = wanted - product.available_quantity
        if difference:
            ProductAdjustment.objects.create(
                product=product, date=today(), quantity=difference, note=note, created_by=self.request.user)
        stock.refresh_product(product.pk)

    def do_create(self, serializer):
        wanted = serializer.validated_data.pop("set_quantity", None)
        product = serializer.save()
        self._set_quantity(product, wanted, "Opening stock")
        return product

    def do_update(self, serializer):
        wanted = serializer.validated_data.pop("set_quantity", None)
        product = serializer.save()
        self._set_quantity(product, wanted, "Count correction")
        return product

    def do_delete(self, obj):
        # Hidden rather than erased, because old bills still point to it.
        obj.is_deleted, obj.is_active = True, False
        obj.save(update_fields=["is_deleted", "is_active", "updated_at"])

    def snapshot(self, obj):
        return self.get_serializer(Product.objects.get(pk=obj.pk)).data

    @action(detail=False, methods=["post"])
    def prices(self, request):
        """Change many selling prices at once. Old bills keep their own price."""
        rows = request.data.get("prices")
        if not isinstance(rows, list) or not rows:
            raise ValidationError({"prices": "Nothing to save."})
        with transaction.atomic():
            for row in rows:
                product = self.get_queryset().filter(pk=row.get("id")).first() if isinstance(row, dict) else None
                if not product:
                    raise ValidationError({"prices": "One of these products no longer exists."})
                form = self.get_serializer(product, data={"selling_price": row.get("selling_price")}, partial=True)
                form.is_valid(raise_exception=True)
                before = product.selling_price
                form.save()
                audit.record(request.user, "edited", self.entity, product.pk, product.name,
                             before={"selling_price": before}, after={"selling_price": product.selling_price})
        return Response(self.get_serializer(self.get_queryset(), many=True).data)

    def _recipe_data(self, product):
        recipe = Recipe.objects.filter(product=product).first()
        base = {
            "product": product.pk, "product_name": product.name, "unit": product.unit,
            "selling_price": product.selling_price, "production_cost": product.production_cost,
            "average_cost": product.average_cost, "recipe": None,
        }
        if recipe:
            cost = stock.recipe_cost(recipe)
            profit = product.selling_price - cost["unit_cost"]
            base["recipe"] = {
                "batch_yield": recipe.batch_yield, "note": recipe.note, **cost,
                "profit_per_unit": rupees(profit),
                "margin": rupees(profit / product.selling_price * 100) if product.selling_price else None,
            }
        return base

    @action(detail=False)
    def recipes(self, request):
        return Response([self._recipe_data(p) for p in self.get_queryset()])

    @action(detail=True, methods=["get", "put", "delete"])
    def recipe(self, request, pk=None):
        product = self.get_object()
        if request.method == "GET":
            return Response(self._recipe_data(product))
        with transaction.atomic():
            before = self._recipe_data(product)["recipe"]
            if request.method == "DELETE":
                Recipe.objects.filter(product=product).delete()
                audit.record(request.user, "deleted", "Recipe", product.pk, product.name, before=before)
            else:
                form = s.RecipeSerializer(data=request.data)
                form.is_valid(raise_exception=True)
                data = form.validated_data
                recipe, _ = Recipe.objects.update_or_create(
                    product=product, defaults={"batch_yield": data["batch_yield"], "note": data["note"]})
                recipe.items.all().delete()
                RecipeItem.objects.bulk_create(RecipeItem(recipe=recipe, **row) for row in data["items"])
                if product.production_cost == 0:
                    self._apply_recipe_cost(product, recipe)
                audit.record(request.user, "edited" if before else "created", "Recipe", product.pk, product.name,
                             before=before, after=self._recipe_data(product)["recipe"])
        return Response(self._recipe_data(self.get_object()))

    def _apply_recipe_cost(self, product, recipe):
        product.production_cost = stock.recipe_cost(recipe)["unit_cost"]
        product.save(update_fields=["production_cost", "updated_at"])

    @action(detail=False, methods=["post"], url_path="recalculate-costs")
    def recalculate_costs(self, request):
        """Set production cost from recipes at the latest purchase prices. Sales are untouched."""
        changed = []
        with transaction.atomic():
            for product in self.get_queryset().filter(recipe__isnull=False):
                before = product.production_cost
                self._apply_recipe_cost(product, product.recipe)
                if before != product.production_cost:
                    changed.append({"name": product.name, "before": before, "after": product.production_cost})
                    audit.record(request.user, "edited", "Product", product.pk, product.name,
                                 before={"production_cost": before},
                                 after={"production_cost": product.production_cost})
        return Response({"changed": changed})


# ---------------------------------------------------------------- Sales


class SaleViewSet(AuditedViewSet):
    entity = "Sale"
    queryset = Sale.objects.prefetch_related("items")
    serializer_class = s.SaleSerializer
    http_method_names = ["get", "post", "put", "head", "options"]  # bills are cancelled, never deleted

    def label(self, obj):
        return f"{obj.bill_number}, ₹{obj.total}"

    def get_queryset(self):
        queryset = self.filter_dates(super().get_queryset(), "business_date")
        params = self.request.query_params
        if params.get("payment_method") in {"cash", "upi"}:
            queryset = queryset.filter(payment_method=params["payment_method"])
        if params.get("status") in {"active", "cancelled"}:
            queryset = queryset.filter(status=params["status"])
        if params.get("search"):
            ids = SaleItem.objects.filter(product_name__icontains=params["search"]).values("sale_id")
            queryset = queryset.filter(Q(bill_number__icontains=params["search"]) | Q(id__in=ids))
        return queryset

    def do_create(self, serializer):
        return sales.create_sale(self.request.user, serializer.validated_data)

    def do_update(self, serializer):
        return sales.update_sale(serializer.instance, serializer.validated_data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reason = str(request.data.get("reason") or "").strip()[:255]
        with transaction.atomic():
            sale = sales.cancel_sale(self.get_object(), reason)
            audit.record(request.user, "cancelled", self.entity, sale.pk, self.label(sale),
                         after={"reason": reason, "total": sale.total})
        return Response(self.get_serializer(sale).data)

    @action(detail=True)
    def history(self, request, pk=None):
        rows = AuditLog.objects.filter(entity=self.entity, entity_id=str(self.get_object().pk)).select_related("user")
        return Response(s.AuditSerializer(rows, many=True).data)

    @action(detail=False, methods=["post"], url_path="fill-missing-costs")
    def fill_missing_costs(self, request):
        count = sales.fill_missing_costs()
        if count:
            audit.record(request.user, "edited", self.entity, label=f"Added missing cost to {count} sold items")
        return Response({"updated": count})


# ---------------------------------------------------------------- Expenses


class ExpenseCategoryViewSet(AuditedViewSet):
    entity = "Expense category"
    queryset = ExpenseCategory.objects.select_related("ingredient")
    serializer_class = s.ExpenseCategorySerializer
    pagination_class = None

    def do_create(self, serializer):
        unit = serializer.validated_data.pop("unit", "") or "kg"
        category = serializer.save()
        if category.kind == ExpenseCategory.STOCK:
            if Ingredient.objects.filter(name__iexact=category.name).exists():
                raise ValidationError({"name": "This ingredient is already in Inventory."})
            category.ingredient = Ingredient.objects.create(name=category.name, unit=unit)
            category.save(update_fields=["ingredient"])
        return category

    def do_update(self, serializer):
        serializer.validated_data.pop("unit", None)
        category = serializer.save()
        if category.ingredient and category.ingredient.name != category.name:
            Ingredient.objects.filter(pk=category.ingredient_id).update(name=category.name)
        return category

    def do_delete(self, obj):
        ing = obj.ingredient
        if obj.expenses.exists() or (ing and (ing.usages.exists() or ing.recipe_items.exists() or ing.opening_stock)):
            raise ValidationError(f"{obj.name} is used in your records. Turn it off instead of deleting it.")
        obj.delete()
        if ing:
            ing.delete()


class ExpenseViewSet(AuditedViewSet):
    entity = "Expense"
    queryset = Expense.objects.select_related("category", "ingredient")
    serializer_class = s.ExpenseSerializer

    def label(self, obj):
        return f"{obj.category.name}, ₹{obj.amount}"

    def get_queryset(self):
        queryset = self.filter_dates(super().get_queryset())
        params = self.request.query_params
        if params.get("payment_method") in {"cash", "upi"}:
            queryset = queryset.filter(payment_method=params["payment_method"])
        if params.get("kind") in {"stock", "operating", "personal"}:
            queryset = queryset.filter(kind=params["kind"])
        if str(params.get("category", "")).isdigit():
            queryset = queryset.filter(category_id=params["category"])
        if str(params.get("ingredient", "")).isdigit():
            queryset = queryset.filter(ingredient_id=params["ingredient"])
        if params.get("search"):
            term = params["search"]
            queryset = queryset.filter(
                Q(description__icontains=term) | Q(category__name__icontains=term) | Q(supplier__icontains=term))
        return queryset

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data["total_amount"] = self.get_queryset().order_by().aggregate(t=Sum("amount"))["t"] or 0
        return response

    def _refresh(self, expense, *old_ids):
        for pk in sorted({i for i in (expense.ingredient_id, *old_ids) if i}):
            stock.refresh_ingredient(pk)
        if expense.kind == ExpenseCategory.STOCK:
            newest = Expense.objects.filter(ingredient=expense.ingredient, kind="stock").order_by("-date", "-created_at", "-id").first()
            if newest.pk == expense.pk:  # the latest price is used for future costing
                Ingredient.objects.filter(pk=expense.ingredient_id).update(
                    purchase_price=cost4(expense.amount / expense.quantity))

    def do_create(self, serializer):
        expense = serializer.save(created_by=self.request.user)
        self._refresh(expense)
        return expense

    def do_update(self, serializer):
        old = serializer.instance.ingredient_id
        expense = serializer.save()
        self._refresh(expense, old)
        return expense

    def do_delete(self, obj):
        ingredient = obj.ingredient_id
        obj.delete()
        if ingredient:
            stock.refresh_ingredient(ingredient)


# ---------------------------------------------------------------- Inventory


def _sum_of(queryset, **match):
    out = DecimalField(max_digits=14, decimal_places=3)
    inner = queryset.filter(ingredient=OuterRef("pk"), **match).order_by().values("ingredient").annotate(
        t=Sum("quantity")).values("t")
    return Coalesce(Subquery(inner, output_field=out), Value(ZERO), output_field=out)


class IngredientViewSet(AuditedViewSet):
    entity = "Ingredient"
    queryset = Ingredient.objects.annotate(
        purchased=_sum_of(Expense.objects, kind="stock"), used=_sum_of(IngredientUsage.objects))
    serializer_class = s.IngredientSerializer
    pagination_class = None

    def snapshot(self, obj):
        return self.get_serializer(self.get_queryset().get(pk=obj.pk)).data

    def do_create(self, serializer):
        name = serializer.validated_data["name"]
        if ExpenseCategory.objects.filter(name__iexact=name).exists():
            raise ValidationError({"name": "An expense category already has this name."})
        ing = serializer.save(opening_cost=serializer.validated_data.get("purchase_price", ZERO))
        ExpenseCategory.objects.create(name=ing.name, kind=ExpenseCategory.STOCK, ingredient=ing)
        return stock.refresh_ingredient(ing.pk)

    def do_update(self, serializer):
        ing = serializer.instance
        extra = {}
        if not ing.purchases.exists() and "purchase_price" in serializer.validated_data:
            extra["opening_cost"] = serializer.validated_data["purchase_price"]
        name = serializer.validated_data.get("name", ing.name)
        if ExpenseCategory.objects.filter(name__iexact=name).exclude(ingredient=ing).exists():
            raise ValidationError({"name": "An expense category already has this name."})
        ing = serializer.save(**extra)
        ExpenseCategory.objects.filter(ingredient=ing).update(name=ing.name, is_active=ing.is_active)
        return stock.refresh_ingredient(ing.pk)

    def do_delete(self, obj):
        if obj.purchases.exists() or obj.usages.exists() or obj.recipe_items.exists():
            raise ValidationError(f"{obj.name} is used in purchases, usage or a recipe. Turn it off instead.")
        obj.delete()


class UsageViewSet(AuditedViewSet):
    entity = "Ingredient usage"
    queryset = IngredientUsage.objects.select_related("ingredient", "batch__product")
    serializer_class = s.UsageSerializer

    def label(self, obj):
        return f"{obj.ingredient.name}, {obj.quantity.normalize():f} {obj.ingredient.unit}"

    def get_queryset(self):
        queryset = self.filter_dates(super().get_queryset())
        if str(self.request.query_params.get("ingredient", "")).isdigit():
            queryset = queryset.filter(ingredient_id=self.request.query_params["ingredient"])
        return queryset

    def _save(self, serializer, old=None):
        if old and old.batch_id:
            raise ValidationError("This came from a production batch. Edit the batch instead.")
        data = serializer.validated_data
        ing = Ingredient.objects.select_for_update().get(
            pk=(data.get("ingredient") or old.ingredient).pk)
        same = old and old.ingredient_id == ing.pk
        old_id, old_qty = (old.ingredient_id, old.quantity) if old else (None, ZERO)
        qty = data.get("quantity", old_qty)
        room = ing.current_stock + (old_qty if same else ZERO)
        if qty > room:
            raise ValidationError({"quantity": f"Only {max(room, ZERO).normalize():f} {ing.unit} of {ing.name} in stock."})
        price = old.unit_cost if same else stock.ingredient_cost(ing)
        extra = {} if old else {"created_by": self.request.user}
        obj = serializer.save(unit_cost=price, cost=rupees(qty * price), **extra)
        for pk in sorted({i for i in (ing.pk, old_id) if i}):
            stock.refresh_ingredient(pk)
        return obj

    def do_create(self, serializer):
        return self._save(serializer)

    def do_update(self, serializer):
        return self._save(serializer, serializer.instance)

    def do_delete(self, obj):
        if obj.batch_id:
            raise ValidationError("This came from a production batch. Delete the batch instead.")
        pk = obj.ingredient_id
        obj.delete()
        stock.refresh_ingredient(pk)


# ---------------------------------------------------------------- Production and wastage


class BatchViewSet(AuditedViewSet):
    entity = "Production"
    queryset = ProductionBatch.objects.select_related("product")
    serializer_class = s.BatchSerializer

    def label(self, obj):
        return f"{obj.product.name}, {obj.quantity.normalize():f} {obj.product.unit}"

    def get_queryset(self):
        return self.filter_dates(super().get_queryset())

    def _save(self, serializer, batch=None):
        data = dict(serializer.validated_data)
        for name in ("product", "date", "quantity"):
            if batch and name not in data:
                data[name] = getattr(batch, name)
        data["total_cost"] = data.pop("typed_cost", None)
        return production.save_batch(self.request.user, data, batch)

    def do_create(self, serializer):
        return self._save(serializer)

    def do_update(self, serializer):
        return self._save(serializer, serializer.instance)

    def do_delete(self, obj):
        production.delete_batch(obj)

    @action(detail=False)
    def preview(self, request):
        """Ingredients and cost for making this quantity, before anything is saved."""
        product = Product.objects.filter(pk=positive_decimal(request.query_params.get("product"), "product")).first()
        if not product:
            raise ValidationError({"product": "Choose a product."})
        return Response(production.preview(product, positive_decimal(request.query_params.get("quantity"), "quantity")))

    @action(detail=False)
    def day(self, request):
        day = parse_day(request.query_params.get("date"), "date") if request.query_params.get("date") else today()
        return Response({"date": day, "rows": production.day_sheet(day)})


class WastageViewSet(AuditedViewSet):
    entity = "Wastage"
    queryset = Wastage.objects.select_related("product")
    serializer_class = s.WastageSerializer

    def label(self, obj):
        return f"{obj.product.name}, {obj.quantity.normalize():f} {obj.product.unit}"

    def get_queryset(self):
        return self.filter_dates(super().get_queryset())

    def _save(self, serializer, wastage=None):
        data = dict(serializer.validated_data)
        for name in ("product", "date", "quantity", "reason"):
            data.setdefault(name, getattr(wastage, name, "unsold"))
        return production.save_wastage(self.request.user, data, wastage)

    def do_create(self, serializer):
        return self._save(serializer)

    def do_update(self, serializer):
        return self._save(serializer, serializer.instance)

    def do_delete(self, obj):
        production.delete_wastage(obj)


# ---------------------------------------------------------------- Cash


class CashAdjustmentViewSet(AuditedViewSet):
    entity = "Cash adjustment"
    queryset = CashAdjustment.objects.all()
    serializer_class = s.CashAdjustmentSerializer

    def label(self, obj):
        return f"{obj.get_direction_display()}, ₹{obj.amount}"

    def get_queryset(self):
        return self.filter_dates(super().get_queryset())

    def do_create(self, serializer):
        return serializer.save(created_by=self.request.user)


class ClosingViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = DailyClosing.objects.all()
    serializer_class = s.ClosingSerializer

    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        audit.record(request.user, "deleted", "Daily closing", obj.pk, f"{obj.date:%d/%m/%Y}",
                     before=self.get_serializer(obj).data)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False)
    def day(self, request):
        day = parse_day(request.query_params.get("date"), "date") if request.query_params.get("date") else today()
        saved = DailyClosing.objects.filter(date=day).first()
        carried = money.opening_cash(day)
        live = money.closing_figures(day, saved.opening_cash if saved else carried["amount"])
        return Response({
            "date": day, "carried": carried, "live": live,
            "saved": self.get_serializer(saved).data if saved else None,
            "changed_since_closing": bool(saved and saved.expected_cash != live["expected_cash"]),
            "adjustments": s.CashAdjustmentSerializer(CashAdjustment.objects.filter(date=day), many=True).data,
        })

    def create(self, request):
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        with transaction.atomic():
            old = DailyClosing.objects.select_for_update().filter(date=data["date"]).first()
            before = self.get_serializer(old).data if old else None
            opening = data.get("opening_cash")
            if opening is None:
                opening = money.opening_cash(data["date"])["amount"]
            figures = money.closing_figures(data["date"], opening)
            closing, _ = DailyClosing.objects.update_or_create(date=data["date"], defaults={
                **figures, "actual_cash": data["actual_cash"], "note": data.get("note", ""),
                "difference": data["actual_cash"] - figures["expected_cash"], "created_by": request.user,
            })
            result = self.get_serializer(closing).data
            audit.record(request.user, "edited" if old else "created", "Daily closing", closing.pk,
                         f"{closing.date:%d/%m/%Y}", before=before, after=result)
        return Response(result, status=status.HTTP_200_OK if old else status.HTTP_201_CREATED)


# ---------------------------------------------------------------- Dashboard, profile, history


class DashboardView(APIView):
    def get(self, request):
        start, end = date_range(request, default="today")
        now = today()
        # One day alone makes an empty-looking chart, so show at least the 7 days up to it.
        chart_start = min(start, end - timedelta(days=6))
        days = money.by_day(chart_start, end)
        first_month = add_months(month_start(end), -5)
        monthly = {}
        for day, row in money.by_day(first_month, end).items():
            bucket = monthly.setdefault(month_start(day), {"sales": ZERO, "profit": ZERO})
            bucket["sales"] += row["sales"]
            bucket["profit"] += row["profit"]
        month = money.profit_and_loss(month_start(now), now)
        sales_rows = Sale.objects.filter(business_date__range=(start, end)).prefetch_related("items")[:6]
        expense_rows = Expense.objects.filter(date__range=(start, end)).select_related("category", "ingredient")[:6]
        ingredients = Ingredient.objects.filter(is_active=True, minimum_stock__gt=0)
        products = Product.objects.filter(is_deleted=False, is_active=True)
        return Response({
            "from": start, "to": end,
            "totals": money.profit_and_loss(start, end),
            "month": {"sales": month["revenue"], "profit": month["net_profit"]},
            "daily": [
                {"date": d, **{k: days[d][k] if d in days else 0
                               for k in ("sales", "expenses", "profit", "cash_sales", "upi_sales")}}
                for d in days_between(chart_start, end)
            ],
            "monthly": [
                {"month": m, **monthly.get(m, {"sales": 0, "profit": 0})}
                for m in (add_months(first_month, i) for i in range(6))
            ],
            "products": money.product_sales(start, end),
            "recent_sales": s.SaleSerializer(sales_rows, many=True).data,
            "recent_expenses": s.ExpenseSerializer(expense_rows, many=True).data,
            "stock_value": money.stock_value(),
            "low_stock": [
                {"id": i.pk, "name": i.name, "stock": i.current_stock, "minimum": i.minimum_stock, "unit": i.unit}
                for i in ingredients if i.current_stock <= i.minimum_stock
            ],
            "setup": {
                "prices_missing": products.filter(selling_price=0).count(),
                "costs_missing": products.filter(production_cost=0, average_cost=0).count(),
                "has_sales": Sale.objects.exists(),
            },
        })


class ProfileView(APIView):
    def get(self, request):
        return Response(s.ProfileSerializer(BusinessProfile.load()).data)

    def put(self, request):
        profile = BusinessProfile.load()
        before = s.ProfileSerializer(profile).data
        form = s.ProfileSerializer(profile, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        form.save()
        audit.record(request.user, "edited", "Business profile", 1, profile.name, before=before, after=form.data)
        return Response(form.data)


class AuditViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = AuditLog.objects.select_related("user")
    serializer_class = s.AuditSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params
        if params.get("entity"):
            queryset = queryset.filter(entity=params["entity"])
        if params.get("search"):
            queryset = queryset.filter(label__icontains=params["search"])
        return queryset

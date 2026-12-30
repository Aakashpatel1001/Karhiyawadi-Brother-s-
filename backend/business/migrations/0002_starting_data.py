"""Products, ingredients and expense categories to start with. No sales or expenses are added."""
from django.db import migrations

PRODUCTS = {
    "Gajar Halwa": ["Normal Gajar Halwa", "Rabdi Gajar Halwa", "Dry Fruits Gajar Halwa"],
    "Tiramisu": ["Classic Tiramisu", "Biscoff Tiramisu", "Biscoff Small Tiramisu"],
}
INGREDIENTS = [
    ("Carrot", "kg"), ("Milk", "litre"), ("Sugar", "kg"), ("Ghee", "kg"), ("Mawa / Khoya", "kg"),
    ("Dry Fruits", "kg"), ("Cream", "litre"), ("Mascarpone Cheese", "kg"), ("Cocoa Powder", "kg"),
    ("Coffee", "kg"), ("Biscoff Spread", "kg"), ("Biscuits", "packet"),
]
OTHER = ["Packaging", "Cups and Containers", "Gas", "Electricity", "Transportation", "Stall Rent",
         "Marketing", "Miscellaneous"]


def add(apps, schema_editor):
    get = lambda name: apps.get_model("business", name).objects  # noqa: E731
    get("BusinessProfile").get_or_create(pk=1)
    for category, names in PRODUCTS.items():
        group, _ = get("ProductCategory").get_or_create(name=category)
        for name in names:
            get("Product").get_or_create(name=name, defaults={"category": group, "unit": "cup"})
    for name, unit in INGREDIENTS:
        ingredient, _ = get("Ingredient").get_or_create(name=name, defaults={"unit": unit})
        get("ExpenseCategory").get_or_create(name=name, defaults={"kind": "stock", "ingredient": ingredient})
    for name in OTHER:
        get("ExpenseCategory").get_or_create(name=name, defaults={"kind": "operating"})
    get("ExpenseCategory").get_or_create(name="Personal spending", defaults={"kind": "personal"})


class Migration(migrations.Migration):
    dependencies = [("business", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]

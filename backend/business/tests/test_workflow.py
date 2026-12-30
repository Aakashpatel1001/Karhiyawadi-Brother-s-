"""Every number here was worked out by hand first, then compared with the app."""
import io
import json
import tempfile
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from openpyxl import load_workbook
from PIL import Image
from rest_framework.test import APIClient

from business.models import AuditLog, Expense, Ingredient, Product, ProductionBatch, Sale
from business.services.exports import indian_number, make_backup, restore_backup
from business.services.numbers import today
from business.services.reports import REPORTS


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("owner", password="Gajar-2026-Halwa")
        self.api = APIClient()
        self.api.force_login(self.user)
        self.day = str(today())
        self.halwa = Product.objects.get(name="Normal Gajar Halwa")
        self.tira = Product.objects.get(name="Classic Tiramisu")
        self.ok("patch", f"products/{self.halwa.pk}/", {"selling_price": 60})
        self.ok("patch", f"products/{self.tira.pk}/", {"selling_price": 120, "production_cost": 50})

    def call(self, method, url, data=None, **kw):
        return getattr(self.api, method)(f"/api/{url}", data, format=kw.pop("format", "json") if method != "get" else None, **kw)

    def ok(self, method, url, data=None, **kw):
        response = self.call(method, url, data, **kw)
        self.assertLess(response.status_code, 300, getattr(response, "data", response))
        return response.data

    def bad(self, method, url, data=None, code=400):
        response = self.call(method, url, data)
        self.assertEqual(response.status_code, code, getattr(response, "data", response))
        return response.data

    def ing(self, name):
        return Ingredient.objects.get(name=name)

    def buy(self, name, qty, amount, pay="cash", **extra):
        return self.ok("post", "expenses/", {"date": self.day, "category": self.ing(name).category.pk, "quantity": qty,
                                             "amount": amount, "payment_method": pay, **extra})

    def spend(self, category, amount, pay="cash", **extra):
        from business.models import ExpenseCategory
        return self.ok("post", "expenses/", {"date": self.day, "category": ExpenseCategory.objects.get(name=category).pk,
                                             "amount": amount, "payment_method": pay, **extra})

    def sell(self, *lines, pay="cash", **extra):
        return self.ok("post", "sales/", {"items": [{"product": p.pk, "quantity": q} for p, q in lines],
                                          "payment_method": pay, **extra})

    def totals(self):
        return self.ok("get", "dashboard/")["totals"]

    def make_halwa(self):
        self.buy("Carrot", 10, 400)
        self.buy("Milk", 10, 600, "upi")
        self.buy("Sugar", 5, 225)
        self.ok("put", f"products/{self.halwa.pk}/recipe/", {"batch_yield": 20, "items": [
            {"ingredient": self.ing("Carrot").pk, "quantity": 4}, {"ingredient": self.ing("Milk").pk, "quantity": 3},
            {"ingredient": self.ing("Sugar").pk, "quantity": 1}]})
        return self.ok("post", "production/", {"product": self.halwa.pk, "date": self.day, "quantity": 20})


class FullDay(Base):
    def test_whole_workflow(self):
        self.assertEqual(Sale.objects.count() + Expense.objects.count(), 0)

        batch = self.make_halwa()
        # 4x40 + 3x60 + 1x45 = 385, /20 = 19.25
        self.assertEqual((float(batch["total_cost"]), float(batch["unit_cost"])), (385, 19.25))
        self.assertEqual(self.ing("Carrot").current_stock, 6)
        self.assertEqual(self.ing("Milk").current_stock, 7)
        recipe = self.ok("get", f"products/{self.halwa.pk}/recipe/")["recipe"]
        self.assertEqual(float(recipe["batch_cost"]), 385)
        self.assertEqual(float(recipe["profit_per_unit"]), 40.75)
        self.assertAlmostEqual(float(recipe["margin"]), 67.92)

        first = self.sell((self.halwa, 5), discount=20)
        self.assertEqual(float(first["total"]), 280)
        self.assertRegex(first["bill_number"], r"^KB-\d{8}-001$")
        second = self.sell((self.halwa, 3), pay="upi")
        self.assertTrue(second["bill_number"].endswith("-002"))
        third = self.sell((self.halwa, 4))
        self.ok("post", f"sales/{third['id']}/cancel/", {"reason": "Wrong order"})
        self.assertEqual(Product.objects.get(pk=self.halwa.pk).available_quantity, 12)

        self.ok("post", "wastage/", {"product": self.halwa.pk, "date": self.day, "quantity": 2, "reason": "spoiled"})
        self.spend("Gas", 100)
        self.spend("Personal spending", 50)

        t = self.totals()
        expected = {"revenue": 460, "orders": 2, "cash_sales": 280, "upi_sales": 180, "cogs": 154, "gross_profit": 306,
                    "operating_expenses": 100, "wastage_cost": 38.5, "net_profit": 167.5, "profit_margin": 36.41,
                    "stock_purchases": 1225, "personal_expenses": 50, "business_expenses": 1325,
                    "cash_expenses": 775, "upi_expenses": 600, "money_left": -915,
                    "items_without_cost": 0, "items_with_estimated_cost": 0}
        for key, value in expected.items():
            self.assertAlmostEqual(float(t[key]), value, msg=key)

        self.ok("post", "cash-adjustments/", {"date": self.day, "direction": "added", "amount": 300})
        self.ok("post", "cash-adjustments/", {"date": self.day, "direction": "withdrawn", "amount": 100})
        closing = self.ok("post", "closings/", {"date": self.day, "opening_cash": 1000, "actual_cash": 700})
        # 1000 + 280 - 775 + 200 = 705
        self.assertEqual((float(closing["expected_cash"]), float(closing["difference"])), (705, -5))

        sheet = self.ok("get", "production/day/")["rows"][0]
        self.assertEqual([float(sheet[k]) for k in ("prepared", "sold", "wasted", "unsold")], [20, 8, 2, 10])

        report = self.ok("get", "reports/profit-loss/")
        rows = {r["line"]: float(r["amount"]) for r in report["sections"][0]["rows"]}
        self.assertEqual(rows["Net profit"], 167.5)

        # a sale entered after closing is pointed out, and the saved closing is not silently changed
        self.sell((self.halwa, 1))
        day = self.ok("get", "closings/day/")
        self.assertTrue(day["changed_since_closing"])
        self.assertEqual(float(day["saved"]["expected_cash"]), 705)

        dash = self.ok("get", "dashboard/")
        self.assertEqual(float(dash["daily"][-1]["sales"]), 520)
        self.assertEqual(float(dash["monthly"][-1]["sales"]), 520)
        self.assertEqual(len(dash["daily"]), 7)


class Sales(Base):
    def test_old_bills_keep_their_price(self):
        bill = self.sell((self.halwa, 2))
        self.ok("post", "products/prices/", {"prices": [{"id": self.halwa.pk, "selling_price": 80}]})
        again = self.ok("get", f"sales/{bill['id']}/")
        self.assertEqual((float(again["items"][0]["unit_price"]), float(again["total"])), (60, 120))
        edited = self.ok("put", f"sales/{bill['id']}/", {"payment_method": "upi", "items": [
            {"product": self.halwa.pk, "quantity": 3}, {"product": self.tira.pk, "quantity": 1}]})
        self.assertEqual(float(edited["total"]), 300)  # 3x60 (old price) + 120
        self.assertEqual(edited["bill_number"], bill["bill_number"])
        history = self.ok("get", f"sales/{bill['id']}/history/")
        self.assertEqual([h["action"] for h in history], ["edited", "created"])

    def test_double_tap_saves_once(self):
        key = str(uuid.uuid4())
        a, b = self.sell((self.halwa, 1), client_key=key), self.sell((self.halwa, 1), client_key=key)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(Sale.objects.count(), 1)
        for _ in range(2):
            self.spend("Gas", 10, client_key=key)
        self.assertEqual(Expense.objects.count(), 1)

    def test_discount_is_shared_exactly(self):
        bill = self.sell((self.halwa, 1), (self.tira, 1), discount=10)
        self.assertEqual(sum(round(float(i["net_total"]) * 100) for i in bill["items"]), 17000)

    def test_rejects_bad_bills(self):
        line = {"product": self.halwa.pk, "quantity": 1}
        self.bad("post", "sales/", {"items": [line], "discount": 61, "payment_method": "cash"})
        self.bad("post", "sales/", {"items": [line], "discount": -1, "payment_method": "cash"})
        self.bad("post", "sales/", {"items": [], "payment_method": "cash"})
        self.bad("post", "sales/", {"items": [line, line], "payment_method": "cash"})
        self.bad("post", "sales/", {"items": [line], "payment_method": "card"})
        self.bad("post", "sales/", {"items": [{"product": self.halwa.pk, "quantity": 0}], "payment_method": "cash"})
        free = Product.objects.get(name="Biscoff Tiramisu")
        self.assertIn("selling price", self.bad("post", "sales/", {"items": [{"product": free.pk, "quantity": 1}],
                                                                   "payment_method": "cash"})["detail"])
        self.assertEqual(Sale.objects.count(), 0)

    def test_cancelled_bill_is_locked(self):
        bill = self.sell((self.halwa, 1))
        self.ok("post", f"sales/{bill['id']}/cancel/")
        self.bad("post", f"sales/{bill['id']}/cancel/")
        self.bad("put", f"sales/{bill['id']}/", {"items": [{"product": self.halwa.pk, "quantity": 2}], "payment_method": "cash"})
        self.bad("delete", f"sales/{bill['id']}/", code=405)
        self.assertEqual(float(self.totals()["revenue"]), 0)

    def test_block_oversell_setting(self):
        self.ok("put", "profile/", {"block_oversell": True})
        self.assertIn("left", self.bad("post", "sales/", {"items": [{"product": self.halwa.pk, "quantity": 1}],
                                                          "payment_method": "cash"})["detail"])

    def test_backdated_sale_uses_that_day(self):
        yesterday = today() - timedelta(days=1)
        bill = self.sell((self.halwa, 1), sold_at=f"{yesterday}T00:10:00+05:30")
        self.assertEqual(bill["business_date"], str(yesterday))  # 18:40 UTC two days ago
        self.assertIn(f"{yesterday:%Y%m%d}", bill["bill_number"])


class Costs(Base):
    def test_sale_before_production_gets_real_cost_later(self):
        self.ok("patch", f"products/{self.halwa.pk}/", {"production_cost": 10})
        self.sell((self.halwa, 4))
        self.assertEqual((float(self.totals()["cogs"]), self.totals()["items_with_estimated_cost"]), (40, 1))
        self.make_halwa()
        self.assertEqual((float(self.totals()["cogs"]), self.totals()["items_with_estimated_cost"]), (77, 0))
        self.assertEqual(Product.objects.get(pk=self.halwa.pk).available_quantity, 16)

    def test_weighted_average_and_history(self):
        self.make_halwa()
        sold = self.sell((self.halwa, 1))
        self.buy("Carrot", 6, 480)  # 6 kg @40 + 6 kg @80 = 60 average
        carrot = self.ing("Carrot")
        self.assertEqual((float(carrot.average_cost), float(carrot.purchase_price)), (60, 80))
        changed = self.ok("post", "products/recalculate-costs/")["changed"]
        self.assertEqual(float(changed[0]["after"]), 27.25)  # (4x80 + 180 + 45) / 20
        self.assertEqual(float(self.ok("get", f"sales/{sold['id']}/")["items"][0]["cost"]), 19.25)
        self.assertEqual(float(self.totals()["cogs"]), 19.25)

    def test_missing_cost_is_flagged_and_fixable(self):
        self.sell((self.halwa, 2))
        self.assertEqual(self.totals()["items_without_cost"], 1)
        self.ok("patch", f"products/{self.halwa.pk}/", {"production_cost": 20})
        self.assertEqual(self.ok("post", "sales/fill-missing-costs/")["updated"], 1)
        self.assertEqual(float(self.totals()["net_profit"]), 80)

    def test_production_edit_and_delete_put_stock_back(self):
        batch = self.make_halwa()
        self.ok("patch", f"production/{batch['id']}/", {"quantity": 10})
        self.assertEqual(float(self.ing("Carrot").current_stock), 8)
        self.assertEqual(Product.objects.get(pk=self.halwa.pk).available_quantity, 10)
        self.ok("delete", f"production/{batch['id']}/")
        self.assertEqual(float(self.ing("Carrot").current_stock), 10)
        self.assertEqual(ProductionBatch.objects.count(), 0)

    def test_shortage_needs_a_yes(self):
        self.make_halwa()
        big = {"product": self.halwa.pk, "date": self.day, "quantity": 100}
        self.assertIn("shortage", self.bad("post", "production/", big)["fields"])
        self.ok("post", "production/", {**big, "allow_shortage": True})

    def test_product_without_recipe(self):
        batch = self.ok("post", "production/", {"product": self.tira.pk, "date": self.day, "quantity": 10})
        self.assertEqual(float(batch["total_cost"]), 500)
        typed = self.ok("post", "production/", {"product": self.tira.pk, "date": self.day, "quantity": 10, "typed_cost": 700})
        self.assertEqual(float(typed["unit_cost"]), 70)
        self.assertEqual(float(Product.objects.get(pk=self.tira.pk).average_cost), 60)

    def test_unsold_stock_is_not_a_loss(self):
        self.make_halwa()
        t = self.totals()
        self.assertEqual((float(t["net_profit"]), float(t["wastage_cost"])), (0, 0))

    def test_wastage_cannot_exceed_stock(self):
        self.bad("post", "wastage/", {"product": self.halwa.pk, "date": self.day, "quantity": 1, "reason": "spoiled"})

    def test_ingredient_usage_kinds(self):
        self.buy("Milk", 10, 600)
        use = lambda reason, qty: self.ok("post", "usage/", {  # noqa: E731
            "ingredient": self.ing("Milk").pk, "date": self.day, "quantity": qty, "reason": reason})
        use("spoiled", 1), use("samples", 2), use("cooking", 1), use("correction", -1)
        t = self.totals()
        self.assertEqual((float(t["wastage_cost"]), float(t["operating_expenses"]), float(t["net_profit"])), (60, 120, -180))
        self.assertEqual(float(self.ing("Milk").current_stock), 7)
        self.bad("post", "usage/", {"ingredient": self.ing("Milk").pk, "date": self.day, "quantity": 8, "reason": "spoiled"})
        self.bad("post", "usage/", {"ingredient": self.ing("Milk").pk, "date": self.day, "quantity": -1, "reason": "spoiled"})


class ExpensesAndStock(Base):
    def test_purchase_edits_flow_into_stock(self):
        row = self.buy("Ghee", 2, 1200)
        self.assertEqual(float(self.ing("Ghee").current_stock), 2)
        self.ok("patch", f"expenses/{row['id']}/", {"quantity": 3, "amount": 1500})
        self.assertEqual((float(self.ing("Ghee").current_stock), float(self.ing("Ghee").average_cost)), (3, 500))
        self.ok("delete", f"expenses/{row['id']}/")
        self.assertEqual(float(self.ing("Ghee").current_stock), 0)
        self.assertTrue(AuditLog.objects.filter(action="deleted", entity="Expense").exists())

    def test_purchase_needs_quantity_and_past_date(self):
        ghee = self.ing("Ghee").category.pk
        self.bad("post", "expenses/", {"date": self.day, "category": ghee, "amount": 100, "payment_method": "cash"})
        self.bad("post", "expenses/", {"date": str(today() + timedelta(days=1)), "category": ghee, "quantity": 1,
                                       "amount": 100, "payment_method": "cash"})
        self.bad("post", "expenses/", {"date": self.day, "category": ghee, "quantity": 1, "amount": -5, "payment_method": "cash"})

    def test_custom_categories(self):
        self.ok("post", "expense-categories/", {"name": "Cardamom", "kind": "stock", "unit": "g"})
        self.assertEqual(self.ing("Cardamom").unit, "g")
        plain = self.ok("post", "expense-categories/", {"name": "Water", "kind": "operating"})
        self.ok("delete", f"expense-categories/{plain['id']}/")
        self.spend("Gas", 10)
        from business.models import ExpenseCategory
        self.bad("delete", f"expense-categories/{ExpenseCategory.objects.get(name='Gas').pk}/")
        self.ok("post", "ingredients/", {"name": "Kesar", "unit": "g", "opening_stock": 5, "purchase_price": 200, "minimum_stock": 5})
        row = next(i for i in self.ok("get", "ingredients/") if i["name"] == "Kesar")
        self.assertEqual((float(row["current_stock"]), row["is_low"], float(row["average_cost"])), (5, True, 200))
        self.assertTrue(ExpenseCategory.objects.filter(name="Kesar", kind="stock").exists())

    def test_filters_and_total(self):
        self.spend("Gas", 100, description="Cylinder refill")
        self.spend("Marketing", 50, "upi")
        self.assertEqual(self.ok("get", "expenses/?search=cylinder")["count"], 1)
        listing = self.ok("get", "expenses/?payment_method=upi")
        self.assertEqual((listing["count"], float(listing["total_amount"])), (1, 50))

    def test_product_quantity_and_delete(self):
        self.ok("patch", f"products/{self.tira.pk}/", {"set_quantity": 7})
        self.assertEqual(Product.objects.get(pk=self.tira.pk).available_quantity, 7)
        self.sell((self.tira, 1))
        self.ok("delete", f"products/{self.tira.pk}/")
        self.assertNotIn("Classic Tiramisu", [p["name"] for p in self.ok("get", "products/")])
        self.assertEqual(float(self.totals()["revenue"]), 120)  # the old bill still counts

    def test_opening_cash_carries_over_unclosed_days(self):
        old, mid = today() - timedelta(days=3), today() - timedelta(days=1)
        self.ok("post", "closings/", {"date": str(old), "opening_cash": 0, "actual_cash": 500})
        self.sell((self.halwa, 1), sold_at=f"{mid}T12:00:00+05:30")
        self.assertEqual(float(self.ok("get", "closings/day/")["carried"]["amount"]), 560)


class ReportsAndSafety(Base):
    def test_every_report_in_every_format(self):
        self.make_halwa()
        self.sell((self.halwa, 2))
        self.spend("Gas", 100, description="=1+1 & <b>x</b>")
        self.ok("post", "wastage/", {"product": self.halwa.pk, "date": self.day, "quantity": 1, "reason": "unsold"})
        for key in REPORTS:
            self.assertTrue(self.ok("get", f"reports/{key}/")["sections"], key)
            book = load_workbook(io.BytesIO(self.api.get(f"/api/reports/{key}/?as=xlsx").content))
            self.assertGreaterEqual(book.worksheets[0].max_row, 6, key)
            self.assertTrue(self.api.get(f"/api/reports/{key}/?as=pdf").content.startswith(b"%PDF"), key)
        book = load_workbook(io.BytesIO(self.api.get("/api/export/").content))
        self.assertIn("=1+1 & <b>x</b>", [c.value for c in book["Expenses"]["D"]])
        self.assertTrue(all(c.data_type != "f" for c in book["Expenses"]["D"]))
        self.assertEqual(self.api.get("/api/reports/nope/").status_code, 404)

    def test_indian_numbers(self):
        self.assertEqual(indian_number("1234567.5"), "12,34,567.50")
        self.assertEqual(indian_number("-100000", 0), "-1,00,000")
        self.assertEqual(indian_number("999"), "999.00")

    def test_must_be_signed_in(self):
        out = APIClient()
        for url in ("products/", "sales/", "dashboard/", "backup/", "export/", "reports/profit-loss/", "history/"):
            self.assertEqual(out.get(f"/api/{url}").status_code, 401, url)
        self.assertEqual(out.get("/media/bills/x.jpg").status_code, 401)

    def test_login_needs_csrf_and_right_password(self):
        out = APIClient(enforce_csrf_checks=True)
        creds = {"username": "owner", "password": "Gajar-2026-Halwa"}
        self.assertEqual(out.post("/api/login/", creds).status_code, 403)
        token = out.get("/api/session/").data["csrf"]
        self.assertEqual(out.post("/api/login/", {**creds, "password": "no"}, HTTP_X_CSRFTOKEN=token).status_code, 401)
        good = out.post("/api/login/", creds, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(good.data["username"], "owner")
        self.assertEqual(out.post("/api/logout/").status_code, 403)  # signed in, but no token
        self.assertEqual(out.post("/api/logout/", HTTP_X_CSRFTOKEN=good.data["csrf"]).status_code, 200)
        self.assertEqual(out.get("/api/products/").status_code, 401)

    def test_login_attempts_are_limited(self):
        out = APIClient()
        codes = [out.post("/api/login/", {"username": "owner", "password": "x"}).status_code for _ in range(11)]
        self.assertEqual((codes[0], codes[-1]), (401, 429))

    def test_change_password(self):
        self.bad("post", "password/", {"current": "wrong", "new": "Tiramisu-77-Cream"})
        self.bad("post", "password/", {"current": "Gajar-2026-Halwa", "new": "12345678"})
        self.ok("post", "password/", {"current": "Gajar-2026-Halwa", "new": "Tiramisu-77-Cream"})
        self.ok("get", "products/")

    def test_photo_rules_and_backup_round_trip(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=Path(folder)):
            buffer = io.BytesIO()
            Image.new("RGB", (20, 20), "orange").save(buffer, "JPEG")
            photo = SimpleUploadedFile("../../evil.html", buffer.getvalue(), "image/jpeg")
            from business.models import ExpenseCategory
            gas = ExpenseCategory.objects.get(name="Gas").pk
            form = {"date": self.day, "category": gas, "amount": 90, "payment_method": "cash"}
            bad = self.api.post("/api/expenses/", {**form, "bill_image": photo})
            self.assertEqual(bad.status_code, 400)
            photo = SimpleUploadedFile("bill.jpeg", buffer.getvalue(), "image/jpeg")
            row = self.api.post("/api/expenses/", {**form, "bill_image": photo}).data
            self.assertRegex(row["bill_image"], r"^/media/bills/[0-9a-f]{32}\.jpg$")
            self.assertEqual(self.api.get(row["bill_image"]).status_code, 200)

            self.make_halwa()
            self.sell((self.halwa, 2))
            before = json.dumps(self.totals(), default=str)
            path = Path(folder) / "backup.zip"
            path.write_bytes(make_backup().read())
            self.assertIn("data.json", zipfile.ZipFile(path).namelist())
            self.sell((self.halwa, 5))
            self.assertNotEqual(before, json.dumps(self.totals(), default=str))
            restore_backup(path)
            self.api.force_login(User.objects.get(username="owner"))
            self.assertEqual(before, json.dumps(self.totals(), default=str))
            self.sell((self.halwa, 1))  # new records must not reuse the restored ids
            self.spend("Gas", 10)

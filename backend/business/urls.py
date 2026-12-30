from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .api import account, files, views

router = DefaultRouter()
router.register("product-categories", views.ProductCategoryViewSet)
router.register("products", views.ProductViewSet)
router.register("sales", views.SaleViewSet)
router.register("expense-categories", views.ExpenseCategoryViewSet)
router.register("expenses", views.ExpenseViewSet)
router.register("ingredients", views.IngredientViewSet)
router.register("usage", views.UsageViewSet)
router.register("production", views.BatchViewSet)
router.register("wastage", views.WastageViewSet)
router.register("cash-adjustments", views.CashAdjustmentViewSet)
router.register("closings", views.ClosingViewSet)
router.register("history", views.AuditViewSet)

urlpatterns = [
    path("session/", account.SessionView.as_view()),
    path("login/", account.LoginView.as_view()),
    path("logout/", account.LogoutView.as_view()),
    path("password/", account.PasswordView.as_view()),
    path("network/", account.NetworkView.as_view()),
    path("dashboard/", views.DashboardView.as_view()),
    path("profile/", views.ProfileView.as_view()),
    path("reports/<slug:key>/", files.ReportView.as_view()),
    path("export/", files.ExportView.as_view()),
    path("backup/", files.BackupView.as_view()),
    path("", include(router.urls)),
]

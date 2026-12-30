from django.http import JsonResponse
from django.urls import include, path, re_path

from business.api.account import app_page, media


def api_not_found(request, *args):
    return JsonResponse({"detail": "Not found.", "fields": {}}, status=404)


urlpatterns = [
    path("api/", include("business.urls")),
    re_path(r"^api/.*$", api_not_found),
    path("media/<path:path>", media),
    re_path(r"^(?!static/|assets/).*$", app_page),
]

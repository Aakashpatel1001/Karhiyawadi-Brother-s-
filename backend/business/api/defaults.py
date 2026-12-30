"""Classes named in settings.REST_FRAMEWORK. Kept apart from the views to avoid circular imports."""
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class SessionAuth(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"  # makes "not signed in" a 401, so the app can show the login page


class Pages(PageNumberPagination):
    page_size_query_param = "page_size"
    max_page_size = 200


PLAIN_WORDS = {
    "A valid number is required.": "Enter a number.",
    "This field is required.": "Fill this in.",
    "This field may not be blank.": "Fill this in.",
    "This field may not be null.": "Fill this in.",
}


def _plain(data):
    if isinstance(data, dict):
        return {key: _plain(value) for key, value in data.items()}
    if isinstance(data, (list, tuple)):
        return [_plain(value) for value in data]
    return PLAIN_WORDS.get(str(data), data)


def _first_message(data):
    if isinstance(data, dict):
        for value in data.values():
            return _first_message(value)
    if isinstance(data, (list, tuple)):
        for value in data:
            if value:
                return _first_message(value)
        return "Please check the form."
    return str(data)


def exception_handler(exc, context):
    if isinstance(exc, ProtectedError):
        return Response(
            {"detail": "This is used in other records, so it can't be deleted.", "fields": {}},
            status=status.HTTP_409_CONFLICT,
        )
    from rest_framework.views import exception_handler as drf_handler  # avoids a circular import

    response = drf_handler(exc, context)
    if response is not None:
        data = _plain(response.data)
        fields = data if isinstance(exc, ValidationError) and isinstance(data, dict) else {}
        response.data = {"detail": _first_message(data), "fields": fields}
    return response

import mimetypes

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import SuspiciousFileOperation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.storage import default_storage
from django.http import FileResponse, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ..models import BusinessProfile
from ..services import audit


def me(user, request):
    profile = BusinessProfile.load()
    return {"username": user.username, "business": profile.name, "instagram": profile.instagram,
            "block_oversell": profile.block_oversell, "csrf": get_token(request)}


class SessionView(APIView):
    """Who is signed in. Also hands the app its CSRF token."""

    permission_classes = [AllowAny]

    def get(self, request):
        if request.user.is_authenticated:
            return Response(me(request.user, request))
        return Response({"username": None, "csrf": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = authenticate(request, username=str(request.data.get("username", "")).strip(),
                            password=str(request.data.get("password", "")))
        if not user:
            raise AuthenticationFailed("Wrong username or password.")
        login(request, user)
        audit.record(user, "signed in", "Account", user.pk, user.username)
        return Response(me(user, request))


class LogoutView(APIView):
    def post(self, request):
        audit.record(request.user, "signed out", "Account", request.user.pk, request.user.username)
        logout(request)
        return Response({"username": None, "csrf": get_token(request)})


class PasswordView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = request.user
        if not user.check_password(str(request.data.get("current", ""))):
            raise ValidationError({"current": "Your current password is wrong."})
        new = str(request.data.get("new", ""))
        try:
            validate_password(new, user)
        except DjangoValidationError as error:
            raise ValidationError({"new": " ".join(error.messages)})
        user.set_password(new)
        user.save(update_fields=["password"])
        update_session_auth_hash(request, user)  # other devices are signed out
        audit.record(user, "changed password", "Account", user.pk, user.username)
        return Response(me(user, request))


class NetworkView(APIView):
    """Addresses to open on a phone."""

    def get(self, request):
        if settings.ON_VERCEL:
            return Response({"online": True, "addresses": [f"https://{request.get_host()}"]})
        ips = [a for a in settings.LAN_ADDRESSES if a.count(".") == 3 and not a.startswith("127.")]
        scheme = "https" if settings.USE_HTTPS else "http"
        return Response({"online": False, "addresses": [f"{scheme}://{ip}:{request.get_port()}" for ip in ips]})


def media(request, path):
    """Bill photos are private, so they are only shown to a signed-in user."""
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Sign in first."}, status=401)
    try:
        photo = default_storage.open(path)
    except (OSError, SuspiciousFileOperation):  # missing, a folder, or outside the photo folder
        return JsonResponse({"detail": "Photo not found."}, status=404)
    response = FileResponse(photo, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")
    response["Cache-Control"] = "private, max-age=86400"
    return response


def app_page(request, *args):
    """Every other address opens the React app, which does its own routing."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponse(
            "The frontend is not built yet. In the frontend folder run: npm install, then npm run build.",
            content_type="text/plain", status=503)
    response = FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response

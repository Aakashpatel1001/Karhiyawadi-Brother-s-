"""Django settings for Kathiyawadi Brothers. Values come from backend/.env."""
import os
import socket
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=""):
    return os.environ.get(name, default).strip()


def env_bool(name, default=False):
    value = env(name)
    return default if value == "" else value.lower() in {"1", "true", "yes", "on"}


def env_list(name):
    return [item.strip() for item in env(name).split(",") if item.strip()]


def lan_addresses():
    """This computer's own addresses, so a phone on the same Wi-Fi can connect."""
    found = set()
    try:
        found.add(socket.gethostname())
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))  # no traffic is sent
            found.add(probe.getsockname()[0])
    except OSError:
        pass
    return sorted(found)


ON_VERCEL = env("VERCEL") == "1"
DEBUG = env_bool("DEBUG", False)
SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "SECRET_KEY is missing. Run the installer (install.bat or install.sh), "
        "or copy backend/.env.example to backend/.env and fill it in. "
        "On Vercel, add it under Settings, Environment Variables."
    )

LAN_ADDRESSES = [] if ON_VERCEL else lan_addresses()
_hosts = env_list("ALLOWED_HOSTS") or ["auto"]
ALLOWED_HOSTS = [h for h in _hosts if h != "auto"]
if "auto" in _hosts:
    ALLOWED_HOSTS += ["localhost", "127.0.0.1", "[::1]", *LAN_ADDRESSES]
if ON_VERCEL:  # the addresses Vercel gives this project, including a custom domain
    ALLOWED_HOSTS += [env(n) for n in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL", "VERCEL_URL") if env(n)]

CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
if DEBUG:
    CSRF_TRUSTED_ORIGINS += ["http://localhost:5173", "http://127.0.0.1:5173"]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "business",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]



def database_settings():
    """DATABASE_URL, the TIDB_* names set by Vercel's TiDB integration, or the DB_* names in .env."""
    if env("DATABASE_URL"):
        url = urlparse(env("DATABASE_URL"))
        return {"NAME": url.path.lstrip("/"), "USER": unquote(url.username or ""),
                "PASSWORD": unquote(url.password or ""), "HOST": url.hostname, "PORT": str(url.port or 3306)}
    if env("TIDB_HOST"):
        return {"NAME": env("TIDB_DATABASE"), "USER": env("TIDB_USER"), "PASSWORD": os.environ.get("TIDB_PASSWORD", ""),
                "HOST": env("TIDB_HOST"), "PORT": env("TIDB_PORT", "4000")}
    return {"NAME": env("DB_NAME", "kathiyawadi_brothers"), "USER": env("DB_USER", "root"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""), "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "3306")}


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        **database_settings(),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
        "TEST": {"CHARSET": "utf8mb4", "COLLATION": "utf8mb4_unicode_ci"},
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}
if env_bool("DB_SSL", ON_VERCEL):  # a database reached over the internet must be encrypted
    import certifi

    DATABASES["default"]["OPTIONS"]["ssl"] = {"ca": env("DB_SSL_CA") or certifi.where(), "check_hostname": True}

if ON_VERCEL:  # several copies of the app can run at once, so login limits are counted in the database
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "business_cache"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# The built React app is served by Django, so one address runs everything.
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
STATIC_URL = "/static/"
if FRONTEND_DIST.exists():
    WHITENOISE_ROOT = FRONTEND_DIST


def WHITENOISE_IMMUTABLE_FILE_TEST(path, url):  # noqa: N802
    return url.startswith("/assets/")  # built files have a hash in their name


MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # Vercel accepts requests up to 4.5 MB
# Vercel's disk is wiped between runs, so there photos are kept in the database.
PHOTOS_IN_DATABASE = env_bool("PHOTOS_IN_DATABASE", ON_VERCEL)
STORAGES = {
    "default": {"BACKEND": "business.storage.DatabaseStorage" if PHOTOS_IN_DATABASE
                else "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
USE_HTTPS = env_bool("USE_HTTPS", ON_VERCEL)
SESSION_COOKIE_SECURE = USE_HTTPS
CSRF_COOKIE_SECURE = USE_HTTPS
if USE_HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
if not USE_HTTPS:
    SECURE_CROSS_ORIGIN_OPENER_POLICY = None  # browsers ignore it on plain http and log a warning
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["business.api.defaults.SessionAuth"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "business.api.defaults.Pages",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "business.api.defaults.exception_handler",
    "COERCE_DECIMAL_TO_STRING": False,
    "DEFAULT_THROTTLE_RATES": {"login": "10/min"},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

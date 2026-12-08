from pathlib import Path

import environ
from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env(DJANGO_DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")
DEBUG = env("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY", default="")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in backend/.env or the environment.")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

CSRF_TRUSTED_ORIGINS = env.list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    default=["http://localhost:5173", "http://127.0.0.1:5173"] if DEBUG else [],
)

# Only browser clients explicitly approved for the public API get CORS headers.
CORS_ALLOWED_ORIGINS = env.list("DJANGO_CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/"
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
SESSION_COOKIE_SECURE = env.bool("DJANGO_SESSION_COOKIE_SECURE", default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool("DJANGO_CSRF_COOKIE_SECURE", default=not DEBUG)
if env.bool("DJANGO_TRUST_PROXY_HTTPS", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "accounts.apps.AccountsConfig",
    "catalog.apps.CatalogConfig",
    "orders.apps.OrdersConfig",
    "shipping.apps.ShippingConfig",
    "support_chat.apps.SupportChatConfig",
    "support_tickets.apps.SupportTicketsConfig",
    "core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
SUPPORT_GUEST_CHAT_ENABLED = env.bool("SUPPORT_GUEST_CHAT_ENABLED", default=True)
SUPPORT_CHAT_AI_ENABLED = env.bool("SUPPORT_CHAT_AI_ENABLED", default=False)
SUPPORT_CHAT_GROUNDED_HELP = env.bool("SUPPORT_CHAT_GROUNDED_HELP", default=False)
STAFF_OPERATIONS_ENABLED = env.bool("STAFF_OPERATIONS_ENABLED", default=DEBUG)
STAFF_OPERATIONS_TIME_ZONE = env("STAFF_OPERATIONS_TIME_ZONE", default="Africa/Lagos")
STAFF_ZOHO_TICKET_URL_TEMPLATE = env("STAFF_ZOHO_TICKET_URL_TEMPLATE", default="")
OPENAI_API_KEY = env("OPENAI_API_KEY", default="")
OPENAI_MODEL = env("OPENAI_MODEL", default="gpt-6-luna")
ZOHO_DESK_ENABLED = env.bool("ZOHO_DESK_ENABLED", default=False)
CLICKUP_ENABLED = env.bool("CLICKUP_ENABLED", default=False)
CLICKUP_API_TOKEN = env("CLICKUP_API_TOKEN", default="")
CLICKUP_LIST_ID = env("CLICKUP_LIST_ID", default="")
CLICKUP_ZOHO_START_AT = env("CLICKUP_ZOHO_START_AT", default="")
ZOHO_DESK_ACCOUNTS_URL = env("ZOHO_DESK_ACCOUNTS_URL", default="")
ZOHO_DESK_API_BASE_URL = env("ZOHO_DESK_API_BASE_URL", default="")
ZOHO_DESK_ORG_ID = env("ZOHO_DESK_ORG_ID", default="")
ZOHO_DESK_DEPARTMENT_ID = env("ZOHO_DESK_DEPARTMENT_ID", default="")
ZOHO_DESK_CLIENT_ID = env("ZOHO_DESK_CLIENT_ID", default="")
ZOHO_DESK_CLIENT_SECRET = env("ZOHO_DESK_CLIENT_SECRET", default="")
ZOHO_DESK_REFRESH_TOKEN = env("ZOHO_DESK_REFRESH_TOKEN", default="")
SUPPORT_WEBSOCKET_ORIGINS = env.list("SUPPORT_WEBSOCKET_ORIGINS", default=CSRF_TRUSTED_ORIGINS if DEBUG else [])

ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

# Optional fast path for newly reviewed support tickets. No broker is used
# until explicitly enabled. Ticket state remains in PostgreSQL.
SUPPORT_TICKET_CELERY_ENABLED = env.bool("SUPPORT_TICKET_CELERY_ENABLED", default=False)
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://127.0.0.1:6382/0")
CELERY_TASK_DEFAULT_QUEUE = "resolve_ai_support"
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_BROKER_CONNECTION_TIMEOUT = 2
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 2, "socket_timeout": 3}
CELERY_WORKER_PREFETCH_MULTIPLIER = 1

# Ticket closure is never enabled by ticket intake.
RESOLUTION_SYNC_ENABLED = env.bool("RESOLUTION_SYNC_ENABLED", default=False)
RESOLUTION_START_AT = env("RESOLUTION_START_AT", default="")
CLICKUP_RESOLVED_STATUS = env("CLICKUP_RESOLVED_STATUS", default="")
ZOHO_RESOLUTION_CLOSED_STATUS = env("ZOHO_RESOLUTION_CLOSED_STATUS", default="Closed")

ZOHO_RESOLUTION_FROM_EMAIL = env("ZOHO_RESOLUTION_FROM_EMAIL", default="")
RESOLUTION_ONLY_RECIPIENT = env("RESOLUTION_ONLY_RECIPIENT", default="")

CLICKUP_RESOLUTION_WEBHOOK_ENABLED = env.bool("CLICKUP_RESOLUTION_WEBHOOK_ENABLED", default=False)
CLICKUP_RESOLUTION_WEBHOOK_ID = env("CLICKUP_RESOLUTION_WEBHOOK_ID", default="")
CLICKUP_WEBHOOK_SECRET = env("CLICKUP_WEBHOOK_SECRET", default="")

RESOLUTION_ONLY_TASK_ID = env("RESOLUTION_ONLY_TASK_ID", default="")

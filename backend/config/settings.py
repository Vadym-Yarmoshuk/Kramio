import os
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from backend.apps.extensions.env import extension_apps_from_env
from backend.apps.observability.errors import init_error_reporting

BASE_DIR = Path(__file__).resolve().parents[2]

DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is not 1.")
    SECRET_KEY = "unsafe-development-key-change-before-deploy"
# The platform's own host names (panel, storefront, internal callers such as Prometheus).
PLATFORM_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]
# Stores can have their own domains (plan U3.12), added in the panel, so Django's fixed
# list cannot hold them. HostMiddleware (first middleware) checks every host instead:
# PLATFORM_HOSTS, then the active store domains; any other host gets 400 as before.
ALLOWED_HOSTS = ["*"]
USE_X_FORWARDED_HOST = True
# Behind a TLS-terminating proxy (Caddy, a load balancer): trust its X-Forwarded-Proto, so
# Django sees HTTPS requests as secure (CSRF origin checks, secure cookies, redirects).
# Enable only when the proxy always sets the header; clients cannot reach Django directly.
if os.getenv("DJANGO_SECURE_PROXY", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "backend.apps.accounts.apps.AccountsConfig",
    "backend.apps.identity.apps.IdentityConfig",
    "backend.apps.organizations.apps.OrganizationsConfig",
    "backend.apps.tenancy.apps.TenancyConfig",
    "backend.apps.stores.apps.StoresConfig",
    "backend.apps.catalog.apps.CatalogConfig",
    "backend.apps.orders.apps.OrdersConfig",
    "backend.apps.carts.apps.CartsConfig",
    "backend.apps.events.apps.EventsConfig",
    "backend.apps.checkout.apps.CheckoutConfig",
    "backend.apps.discounts.apps.DiscountsConfig",
    "backend.apps.invoices.apps.InvoicesConfig",
    "backend.apps.shipping.apps.ShippingConfig",
    "backend.apps.buyers.apps.BuyersConfig",
    "backend.apps.payments.apps.PaymentsConfig",
    "backend.apps.digital.apps.DigitalConfig",
    "backend.apps.demo.apps.DemoConfig",
    "backend.apps.seo.apps.SeoConfig",
    "backend.apps.exchange.apps.ExchangeConfig",
    "backend.apps.integrations.apps.IntegrationsConfig",
    "backend.apps.activity.apps.ActivityConfig",
    "backend.apps.privacy.apps.PrivacyConfig",
    "backend.apps.emails.apps.EmailsConfig",
    "backend.apps.savedfilters.apps.SavedFiltersConfig",
    "backend.apps.notifications.apps.NotificationsConfig",
    "backend.apps.onboarding.apps.OnboardingConfig",
    "backend.apps.reports.apps.ReportsConfig",
    "backend.apps.reviews.apps.ReviewsConfig",
    "backend.apps.domains.apps.DomainsConfig",
]
# Optional modules outside the Core (e.g. the Pro package), comma-separated app paths.
# See backend/apps/extensions/__init__.py and docs/extensions.md.
INSTALLED_APPS += extension_apps_from_env()

MIDDLEWARE = [
    # First, so every later log line carries the request ID.
    "backend.apps.observability.request_id.RequestIDMiddleware",
    # Before anything reads the host: platform names and active store domains only.
    "backend.apps.domains.middleware.HostMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Marks panel write requests for the activity log (backend/apps/activity/capture.py).
    "backend.apps.activity.capture.ActivityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "commerce"),
        "USER": os.getenv("POSTGRES_USER", "commerce"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "commerce-local-only"),
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "backend.apps.identity.oidc.KeycloakOIDCBackend",
    "django.contrib.auth.backends.ModelBackend",
]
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
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SESSION_COOKIE_HTTPONLY = True
# Panel sessions end after 12 hours; signing in again is silent while Keycloak's session lasts.
SESSION_COOKIE_AGE = int(os.getenv("SESSION_COOKIE_AGE", str(12 * 60 * 60)))
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_NAME = os.getenv(
    "SESSION_COOKIE_NAME", "commerce_session" if DEBUG else "__Host-commerce_session"
)
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG

KEYCLOAK_ISSUER = os.getenv("OIDC_ISSUER", "http://localhost:8081/realms/commerce-platform")
KEYCLOAK_INTERNAL_URL = os.getenv("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080")
# The realm comes from the issuer URL (…/realms/<realm>), so renaming it needs only OIDC_ISSUER.
OIDC_REALM_PATH = (
    f"/realms/{KEYCLOAK_ISSUER.rstrip('/').rsplit('/realms/', 1)[1]}/protocol/openid-connect"
)
OIDC_RP_CLIENT_ID = os.getenv("OIDC_CLIENT_ID", "commerce-platform-bff")
OIDC_RP_CLIENT_SECRET = os.getenv("OIDC_CLIENT_SECRET", "local-development-only-client-secret")
OIDC_OP_AUTHORIZATION_ENDPOINT = f"{KEYCLOAK_ISSUER}/protocol/openid-connect/auth"
OIDC_OP_TOKEN_ENDPOINT = f"{KEYCLOAK_INTERNAL_URL}{OIDC_REALM_PATH}/token"
OIDC_OP_USER_ENDPOINT = f"{KEYCLOAK_INTERNAL_URL}{OIDC_REALM_PATH}/userinfo"
OIDC_OP_JWKS_ENDPOINT = f"{KEYCLOAK_INTERNAL_URL}{OIDC_REALM_PATH}/certs"
OIDC_RP_SIGN_ALGO = "RS256"
OIDC_RP_SCOPES = "openid profile email"
OIDC_USE_PKCE = True
OIDC_PKCE_CODE_CHALLENGE_METHOD = "S256"
OIDC_USE_NONCE = True
OIDC_CREATE_USER = True
OIDC_STORE_ACCESS_TOKEN = False
# Kept in the server-side session only, as the id_token_hint for logout at Keycloak.
OIDC_STORE_ID_TOKEN = True
OIDC_AUTHENTICATION_CALLBACK_URL = "oidc_authentication_callback"
LOGIN_REDIRECT_URL = "/"
LOGIN_REDIRECT_URL_FAILURE = "/?login=failed"
OIDC_VERIFY_SSL = not DEBUG
# The merchant panel (sign-in, invitations) and the public storefront are separate apps on
# separate hosts, so the panel session cookie never reaches the storefront. A single-host
# setup leaves STOREFRONT_BASE_URL unset; it then equals APP_BASE_URL.
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8080").rstrip("/")
STOREFRONT_BASE_URL = os.getenv("STOREFRONT_BASE_URL", APP_BASE_URL).rstrip("/")
# Buyer accounts in the storefront (backend/apps/buyers): a separate Keycloak realm, so
# buyers can never sign in to the panel. Off in production until the realm exists there.
BUYER_ACCOUNTS_ENABLED = os.getenv("BUYER_ACCOUNTS_ENABLED", "1" if DEBUG else "0") == "1"
BUYER_OIDC_REALM = os.getenv("BUYER_OIDC_REALM", "kramio-buyers")
BUYER_OIDC_CLIENT_ID = os.getenv("BUYER_OIDC_CLIENT_ID", "kramio-storefront")
BUYER_OIDC_CLIENT_SECRET = os.getenv(
    "BUYER_OIDC_CLIENT_SECRET", "local-development-only-storefront-secret"
)
# Public (browser) and internal (server-to-server) Keycloak URLs of the buyer realm.
BUYER_OIDC_ISSUER = (
    f"{KEYCLOAK_ISSUER.rstrip('/').rsplit('/realms/', 1)[0]}/realms/{BUYER_OIDC_REALM}"
)
BUYER_OIDC_INTERNAL_URL = f"{KEYCLOAK_INTERNAL_URL}/realms/{BUYER_OIDC_REALM}"
# Storefront pages get server-side metadata (backend/apps/seo). Django reads the built
# storefront.html from a URL (the Vite dev server, or an internal static site in
# production) or a file path, and caches it outside debug.
STOREFRONT_HTML_URL = os.getenv("STOREFRONT_HTML_URL", "http://frontend:5173/storefront.html")
STOREFRONT_HTML_CACHE_SECONDS = int(
    os.getenv("STOREFRONT_HTML_CACHE_SECONDS", "0" if DEBUG else "300")
)
# Both public hosts are always allowed, so a new storefront host needs no second setting.
for _base_url in (APP_BASE_URL, STOREFRONT_BASE_URL):
    _host = urlsplit(_base_url).hostname
    if _host and _host not in PLATFORM_HOSTS:
        PLATFORM_HOSTS.append(_host)
# Store domains (plan U3.12) point here: a CNAME to this name, or A/AAAA records with its
# addresses. Empty: the storefront host.
CUSTOM_DOMAIN_TARGET = os.getenv("CUSTOM_DOMAIN_TARGET", "").strip()
OBJECT_STORAGE_ENDPOINT_URL = os.getenv("OBJECT_STORAGE_ENDPOINT_URL", "http://object-storage:9000")
OBJECT_STORAGE_ACCESS_KEY = os.getenv("OBJECT_STORAGE_ACCESS_KEY", "commerce-storage")
OBJECT_STORAGE_SECRET_KEY = os.getenv("OBJECT_STORAGE_SECRET_KEY", "local-storage-secret-change")
OBJECT_STORAGE_BUCKET = os.getenv("OBJECT_STORAGE_BUCKET", "commerce-private")
OBJECT_STORAGE_REGION = os.getenv("OBJECT_STORAGE_REGION", "us-east-1")
MAX_PRODUCT_IMAGE_SIZE = 10 * 1024 * 1024
# Widths (px) of the WebP renditions made for each product image (catalog/renditions.py).
PRODUCT_IMAGE_WIDTHS = (320, 640, 1280)

# Cache: Valkey when REDIS_URL is set (Docker Compose), otherwise per-process memory
# (tests and CI). Rate limits and the readiness check use it.
REDIS_URL = os.getenv("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "kramio",
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Plan U2.8: public catalog answers (products, categories, store) stay in the cache this
# long at most; any catalog change makes them stale at once (version per organization).
CATALOG_CACHE_SECONDS = int(os.getenv("CATALOG_CACHE_SECONDS", "300"))

# Reverse proxies in front of Django (Nginx = 1). Rate limits read the client IP from
# X-Forwarded-For through this many proxies. Use 0 if Django is reachable directly.
TRUSTED_PROXY_COUNT = int(os.getenv("TRUSTED_PROXY_COUNT", "1"))

# Per client IP, for endpoints decorated with backend.apps.security.ratelimit.rate_limit.
# Invitation emails one organization may send per 24 hours (anti-abuse).
INVITATIONS_PER_DAY = int(os.getenv("INVITATIONS_PER_DAY", "50"))

# TrueType fonts for invoice PDFs (DejaVu covers Polish and other accented letters). The
# backend image installs fonts-dejavu-core; elsewhere install it or point to another folder.
INVOICE_FONT_DIR = os.getenv("INVOICE_FONT_DIR", "/usr/share/fonts/truetype/dejavu")

RATE_LIMITS = {
    "storefront_write": os.getenv("RATE_LIMIT_STOREFRONT_WRITE", "120/min"),
    "checkout": os.getenv("RATE_LIMIT_CHECKOUT", "10/min"),
    "sensitive": os.getenv("RATE_LIMIT_SENSITIVE", "20/min"),
    # Pickup point search: each request may call the carrier.
    "pickup_points": os.getenv("RATE_LIMIT_PICKUP_POINTS", "60/min"),
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # First, so a bad key answers 401; requests without a key are unchanged (403).
        "backend.apps.integrations.authentication.ApiKeyAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # Global limits for every DRF endpoint; stricter limits use rate_limit().
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.getenv("THROTTLE_ANON", "600/min"),
        "user": os.getenv("THROTTLE_USER", "1200/min"),
    },
    "NUM_PROXIES": TRUSTED_PROXY_COUNT,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

# OpenAPI schema (/api/schema/) and Swagger UI (/api/docs/). Public in debug; staff-only
# otherwise, unless API_DOCS_PUBLIC=1 (for example for a public demo).
API_DOCS_PUBLIC = os.getenv("API_DOCS_PUBLIC", "1" if DEBUG else "0") == "1"
SPECTACULAR_SETTINGS = {
    "TITLE": "Kramio API",
    "DESCRIPTION": (
        "Multi-tenant SaaS commerce API. Merchant-panel endpoints use the session cookie "
        "and the organization selected on the server; storefront endpoints are public."
    ),
    "VERSION": "1.0.0",
    "SCHEMA_PATH_PREFIX": "/api/v1",
    "SERVE_INCLUDE_SCHEMA": False,
    # Separate request and response components: read-only fields stay out of inputs.
    "COMPONENT_SPLIT_REQUEST": True,
    # Readable names for choice sets that share a field name ("status", "role", "type").
    "ENUM_NAME_OVERRIDES": {
        "OrganizationStatusEnum": "backend.apps.organizations.models.Organization.Status",
        "MembershipRoleEnum": "backend.apps.organizations.models.Membership.Role",
        "MembershipStatusEnum": "backend.apps.organizations.models.Membership.Status",
        "InvitableRoleEnum": "backend.apps.organizations.serializers.INVITABLE_ROLES",
        "ManageableMemberStatusEnum": (
            "backend.apps.organizations.serializers.MANAGEABLE_MEMBER_STATUSES"
        ),
        "StoreStatusEnum": "backend.apps.stores.models.Store.Status",
        "StoreDomainProblemEnum": "backend.apps.domains.models.StoreDomain.Problem",
        "ApiKeyRoleEnum": "backend.apps.integrations.keys.KEY_ROLE_CHOICES",
        "ApiKeyStatusEnum": "backend.apps.integrations.keys.KEY_STATUS_CHOICES",
        # Refunds and webhook deliveries share pending, succeeded, failed.
        "RefundStatusEnum": "backend.apps.payments.models.Refund.Status",
        "WebhookEventTypeEnum": "backend.apps.integrations.webhook_api.EVENT_CHOICES",
        "ProductTypeEnum": "backend.apps.catalog.models.Product.Type",
        "ProductStatusEnum": "backend.apps.catalog.models.Product.Status",
        # Variants and categories share the same values: active, archived.
        "ActiveArchivedStatusEnum": "backend.apps.catalog.models.Category.Status",
        "AddressTypeEnum": "backend.apps.orders.models.CustomerAddress.Type",
        "OrderStatusEnum": "backend.apps.orders.models.Order.Status",
        "DiscountKindEnum": "backend.apps.discounts.models.DiscountCode.Kind",
        "OrderSourceEnum": "backend.apps.orders.models.Order.Source",
        "PaymentStatusEnum": "backend.apps.orders.models.Order.PaymentStatus",
        "DigitalDeliveryStatusEnum": "backend.apps.digital.models.DigitalDelivery.Status",
        "ShipmentStatusEnum": "backend.apps.shipping.models.Shipment.Status",
        "ManualShipmentStatusEnum": "backend.apps.shipping.serializers.MANUAL_STATUS_CHOICES",
        "DigitalDeliveryActionEnum": "backend.apps.digital.serializers.DELIVERY_ACTIONS",
        "DownloadUnavailableReasonEnum": "backend.apps.digital.serializers.UNAVAILABLE_REASONS",
        "OnboardingStepKeyEnum": "backend.apps.onboarding.services.STEPS",
        "ReportGroupEnum": "backend.apps.reports.services.GROUPS",
        "ReviewStatusEnum": "backend.apps.reviews.models.Review.Status",
    },
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "backend.apps.openapi.require_response_fields",
    ],
    "SERVE_PERMISSIONS": [
        "rest_framework.permissions.AllowAny"
        if API_DOCS_PUBLIC
        else "rest_framework.permissions.IsAdminUser"
    ],
}

# Django 6.1+ mail configuration. The test runner swaps every mailer for locmem.
MAILERS = {
    "default": {
        "BACKEND": os.getenv("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend"),
        "OPTIONS": {
            "host": os.getenv("EMAIL_HOST", "localhost"),
            "port": int(os.getenv("EMAIL_PORT", "1025")),
            "username": os.getenv("EMAIL_HOST_USER", ""),
            "password": os.getenv("EMAIL_HOST_PASSWORD", ""),
            "use_tls": os.getenv("EMAIL_USE_TLS", "0") == "1",
            "timeout": 10,
        },
    }
}
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "Kramio <no-reply@localhost>")
# Plan U2.15: the product name in emails to merchants (invitations, alerts) and their
# language ("en" or "pl"). Buyer emails use the store's name, colour, logo and locale.
APP_NAME = os.getenv("APP_NAME", "Kramio")
PANEL_EMAIL_LANGUAGE = os.getenv("PANEL_EMAIL_LANGUAGE", "en")

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "amqp://guest:guest@localhost:5672//")
# Wait for RabbitMQ to confirm each published message, so a lost publish is detected.
CELERY_BROKER_TRANSPORT_OPTIONS = {"confirm_publish": True}
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_DEFAULT_QUEUE = "commerce.default"
CELERY_TASK_ROUTES = {
    "events.dispatch_outbox": {"queue": "commerce.outbox"},
    "events.purge_outbox": {"queue": "commerce.outbox"},
}
CELERY_BEAT_SCHEDULE = {
    # Fallback for events whose immediate dispatch request was lost.
    "dispatch-outbox": {"task": "events.dispatch_outbox", "schedule": 15.0},
    "purge-outbox": {"task": "events.purge_outbox", "schedule": 60 * 60},
    # Cancel unpaid checkout orders after their payment deadline and release their stock.
    "expire-unpaid-orders": {"task": "payments.expire_unpaid_orders", "schedule": 60 * 60},
    "expire-panel-orders": {"task": "orders.expire_panel_orders", "schedule": 60 * 60},
    # DNS checks of store domains (plan U3.12).
    "check-store-domains": {"task": "domains.check_due", "schedule": 10 * 60},
    # Delete expired, empty and old converted guest carts.
    "purge-carts": {"task": "carts.purge", "schedule": 24 * 60 * 60},
    # Read tracking of open shipments from their carriers (webhooks may not reach us).
    "refresh-shipments": {"task": "shipping.refresh_shipments", "schedule": 15 * 60},
    # Outgoing webhooks: attempts that are due, and old deliveries.
    "retry-webhooks": {"task": "integrations.retry_webhooks", "schedule": 60.0},
    "purge-activity": {"task": "activity.purge", "schedule": 24 * 60 * 60},
    # GDPR retention: inactive customers (when an organization chose it), download details.
    "privacy-retention": {"task": "privacy.apply_retention", "schedule": 24 * 60 * 60},
    "purge-webhook-deliveries": {
        "task": "integrations.purge_webhook_deliveries",
        "schedule": 24 * 60 * 60,
    },
    "purge-notifications": {"task": "notifications.purge", "schedule": 24 * 60 * 60},
}
# Plan U3.16: panel notifications are deleted after this many days.
NOTIFICATION_RETENTION_DAYS = int(os.getenv("NOTIFICATION_RETENTION_DAYS", "90"))

# Simulated online payment gateway for local development only. Never enable in production.
CHECKOUT_FAKE_PAYMENTS = os.getenv("CHECKOUT_FAKE_PAYMENTS", "1" if DEBUG else "0") == "1"

# Simulated parcel carrier (lockers, courier, labels, tracking) for local development only.
SHIPPING_FAKE_CARRIER = (
    os.getenv("SHIPPING_FAKE_CARRIER", "1" if CHECKOUT_FAKE_PAYMENTS else "0") == "1"
)
# Open shipments are checked at their carrier at most this often.
SHIPPING_REFRESH_MINUTES = int(os.getenv("SHIPPING_REFRESH_MINUTES", "30"))

# Unpaid checkout orders are cancelled (stock released) after the payment deadline:
# bank transfer = the store's due days + this grace; online providers = this timeout.
BANK_TRANSFER_GRACE_DAYS = int(os.getenv("BANK_TRANSFER_GRACE_DAYS", "2"))
ONLINE_PAYMENT_TIMEOUT_HOURS = int(os.getenv("ONLINE_PAYMENT_TIMEOUT_HOURS", "24"))
# Items in one storefront order (unpaid orders reserve stock).
CHECKOUT_MAX_UNITS_PER_ORDER = int(os.getenv("CHECKOUT_MAX_UNITS_PER_ORDER", "50"))

# Digital delivery: largest file a merchant may upload (keep Nginx client_max_body_size
# for the digital-assets URLs above it) and how long a signed download link works.
DIGITAL_MAX_FILE_MB = int(os.getenv("DIGITAL_MAX_FILE_MB", "200"))
DIGITAL_LINK_TTL_SECONDS = int(os.getenv("DIGITAL_LINK_TTL_SECONDS", "300"))

# Online demo: `manage.py seed_demo` creates the demo organization and account. With
# DEMO_MODE=1 the data and the demo password are reset every night at 03:00 UTC, mail goes
# only to example domains, and invitations accept only example addresses.
DEMO_MODE = os.getenv("DEMO_MODE", "0") == "1"
DEMO_EMAIL = os.getenv("DEMO_EMAIL", "demo@example.com")
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "kramio-demo")
DEMO_ORGANIZATION_SLUG = "kramio-demo"
if DEMO_MODE:
    from celery.schedules import crontab

    CELERY_BEAT_SCHEDULE["reset-demo"] = {
        "task": "demo.reset",
        "schedule": crontab(hour=3, minute=0),
    }
    MAILERS["default"]["BACKEND"] = "backend.apps.demo.mail.DemoSafeEmailBackend"

OUTBOX_DISPATCH_ON_COMMIT = os.getenv("OUTBOX_DISPATCH_ON_COMMIT", "1") == "1"
OUTBOX_RETENTION_DAYS = 30

# Outgoing webhooks (docs/guides/webhooks.md). Local development may send to http:// and
# to private addresses (a receiver in Docker); production allows only public https.
WEBHOOKS_ALLOW_HTTP = os.getenv("WEBHOOKS_ALLOW_HTTP", "1" if DEBUG else "0") == "1"
WEBHOOKS_ALLOW_PRIVATE = os.getenv("WEBHOOKS_ALLOW_PRIVATE", "1" if DEBUG else "0") == "1"
WEBHOOK_DISABLE_AFTER_DAYS = 3
WEBHOOK_DELIVERY_RETENTION_DAYS = 30

# Activity log entries older than this are deleted every night (they hold personal data).
ACTIVITY_RETENTION_DAYS = int(os.getenv("ACTIVITY_RETENTION_DAYS", "365"))
# GDPR (docs/guides/privacy.md): IP networks and browsers of digital downloads, and how
# many inactive customers the nightly job erases per organization.
DOWNLOAD_DETAILS_RETENTION_DAYS = int(os.getenv("DOWNLOAD_DETAILS_RETENTION_DAYS", "90"))
PRIVACY_BATCH_SIZE = 500
# Invitations expire after 7 days, so their tokens are never needed after that.
OUTBOX_SENSITIVE_RETENTION_DAYS = 8

# Logging: one JSON object per line (LOG_FORMAT=json, default outside DEBUG) or readable
# text (LOG_FORMAT=text, default with DEBUG=1). Every line carries the request ID.
LOG_FORMAT = os.getenv("LOG_FORMAT", "text" if DEBUG else "json")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "backend.apps.observability.request_id.RequestIDLogFilter"}},
    "formatters": {
        "json": {"()": "backend.apps.observability.logging.JsonFormatter"},
        "text": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "json" if LOG_FORMAT == "json" else "text",
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        # Health probes and static files would flood the request log.
        "django.server": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}

# Production must not run with the public development defaults from this file or
# compose.yaml. Only the names are reported, never the values.
if not DEBUG:
    _development_defaults = {
        "POSTGRES_PASSWORD": (DATABASES["default"]["PASSWORD"], "commerce-local-only"),
        "OIDC_CLIENT_SECRET": (OIDC_RP_CLIENT_SECRET, "local-development-only-client-secret"),
        "BUYER_OIDC_CLIENT_SECRET": (
            BUYER_OIDC_CLIENT_SECRET if BUYER_ACCOUNTS_ENABLED else "",
            "local-development-only-storefront-secret",
        ),
        "OBJECT_STORAGE_SECRET_KEY": (OBJECT_STORAGE_SECRET_KEY, "local-storage-secret-change"),
        "CELERY_BROKER_URL": (CELERY_BROKER_URL, "amqp://guest:guest@localhost:5672//"),
        "DJANGO_SECRET_KEY": (SECRET_KEY, "local-only-change-me"),
    }
    _unsafe = sorted(
        name for name, (value, default) in _development_defaults.items() if value == default
    )
    if _unsafe:
        raise ImproperlyConfigured(
            "Production settings use public development defaults; set real values for: "
            + ", ".join(_unsafe)
        )

# Error reporting to Sentry or a compatible service (GlitchTip): on when SENTRY_DSN is set.
# Personal data and secrets are removed before sending (backend/apps/observability/errors).
try:
    with open(BASE_DIR / "pyproject.toml", "rb") as _pyproject:
        APP_VERSION = tomllib.load(_pyproject)["project"]["version"]
except OSError, KeyError:
    APP_VERSION = "unknown"
ERROR_REPORTING = init_error_reporting(debug=DEBUG, version=APP_VERSION)

# Prometheus metrics (plan U2.4): `GET /api/metrics/` with `Authorization: Bearer <token>`;
# off (404) when empty. A short token would be easy to guess.
METRICS_TOKEN = os.getenv("METRICS_TOKEN", "").strip()
if METRICS_TOKEN and len(METRICS_TOKEN) < 32:
    raise ImproperlyConfigured("METRICS_TOKEN must be at least 32 characters long.")

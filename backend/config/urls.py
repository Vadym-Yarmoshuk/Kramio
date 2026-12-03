from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from backend.apps.buyers import urls as buyer_urls
from backend.apps.checkout import urls as checkout_urls
from backend.apps.digital import urls as digital_urls
from backend.apps.domains import api as domain_api
from backend.apps.extensions.urls import extension_urlpatterns
from backend.apps.invoices import urls as invoice_urls
from backend.apps.observability import health, metrics
from backend.apps.payments import urls as payment_urls
from backend.apps.shipping import urls as shipping_urls

urlpatterns = [
    path("admin/", admin.site.urls),
    # `api/health/` is kept for existing probes; it is the same as `live`.
    path("api/health/", health.live, name="health"),
    path("api/health/live/", health.live, name="health-live"),
    path("api/health/ready/", health.ready, name="health-ready"),
    # Prometheus (plan U2.4): needs METRICS_TOKEN; keep it off the public proxy.
    path("api/metrics/", metrics.metrics, name="metrics"),
    # Caddy's on-demand TLS check (plan U3.12): internal, the proxies answer 404 for it.
    path("api/internal/domains/ask/", domain_api.ask, name="domain-ask"),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/v1/identity/", include("backend.apps.identity.urls")),
    path("api/v1/organizations/", include("backend.apps.organizations.urls")),
    path("api/v1/stores/", include("backend.apps.stores.urls")),
    path("api/v1/stores/", include("backend.apps.domains.urls")),
    path("api/v1/products/", include("backend.apps.catalog.urls")),
    path("api/v1/products/", include(digital_urls.product_urlpatterns)),
    path("api/v1/categories/", include("backend.apps.catalog.category_urls")),
    path("api/v1/warehouses/", include("backend.apps.catalog.warehouse_urls")),
    path("api/v1/inventory/", include("backend.apps.catalog.inventory_urls")),
    path("api/v1/exchange/", include("backend.apps.exchange.urls")),
    path("api/v1/integrations/", include("backend.apps.integrations.urls")),
    path("api/v1/activity/", include("backend.apps.activity.urls")),
    path("api/v1/privacy/", include("backend.apps.privacy.urls")),
    path("api/v1/search/", include("backend.apps.search.urls")),
    path("api/v1/saved-filters/", include("backend.apps.savedfilters.urls")),
    path("api/v1/notifications/", include("backend.apps.notifications.urls")),
    path("api/v1/onboarding/", include("backend.apps.onboarding.urls")),
    path("api/v1/reports/", include("backend.apps.reports.urls")),
    path("api/v1/reviews/", include("backend.apps.reviews.urls")),
    path("api/v1/orders/", include("backend.apps.orders.urls")),
    path("api/v1/orders/", include(checkout_urls.staff_urlpatterns)),
    path("api/v1/orders/", include(payment_urls.staff_urlpatterns)),
    path("api/v1/orders/", include(digital_urls.order_urlpatterns)),
    path("api/v1/orders/", include(invoice_urls.order_urlpatterns)),
    path("api/v1/orders/", include(shipping_urls.order_urlpatterns)),
    path("api/v1/payments/", include(payment_urls.webhook_urlpatterns)),
    path("api/v1/shipping/", include(shipping_urls.urlpatterns)),
    path("api/v1/storefront/", include("backend.apps.carts.urls")),
    path("api/v1/storefront/", include(checkout_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(digital_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(invoice_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(shipping_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(buyer_urls.storefront_urlpatterns)),
    # Modules from KRAMIO_EXTENSIONS that declare `api_urls` (see backend/apps/extensions).
    *extension_urlpatterns(),
    # Storefront pages with metadata, robots.txt and sitemaps (the storefront host).
    path("", include("backend.apps.seo.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

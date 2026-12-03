"""URLs of a store's own domain (plan U3.12): the storefront and its API, nothing else.

HostMiddleware (backend/apps/domains/middleware.py) picks this URLconf for an active
store domain. The panel, its API, Django admin, webhooks and metrics stay on the
platform's own hosts.
"""

from django.urls import include, path

from backend.apps.buyers import urls as buyer_urls
from backend.apps.checkout import urls as checkout_urls
from backend.apps.digital import urls as digital_urls
from backend.apps.invoices import urls as invoice_urls
from backend.apps.seo import views as seo_views
from backend.apps.shipping import urls as shipping_urls

urlpatterns = [
    path("api/v1/storefront/", include("backend.apps.carts.urls")),
    path("api/v1/storefront/", include(checkout_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(digital_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(invoice_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(shipping_urls.storefront_urlpatterns)),
    path("api/v1/storefront/", include(buyer_urls.storefront_urlpatterns)),
    path("robots.txt", seo_views.domain_robots_txt, name="domain-robots-txt"),
    path("sitemap.xml", seo_views.domain_sitemap, name="domain-sitemap"),
    path("store/<uuid:store_id>/", seo_views.domain_store_path, name="domain-store-path"),
    path(
        "store/<uuid:store_id>/<path:rest>",
        seo_views.domain_store_path,
        name="domain-store-subpath",
    ),
    path("", seo_views.domain_page, name="domain-page"),
    # Any other path that is not the API is a page of the app (product, checkout, ...).
    path("<path:rest>", seo_views.domain_page, name="domain-subpage"),
]

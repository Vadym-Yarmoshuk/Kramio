from django.urls import path

from backend.apps.seo import views

# Pages of the storefront app on the storefront host. The proxy sends these paths to
# Django; scripts and styles still come from the static build.
urlpatterns = [
    path("robots.txt", views.robots_txt, name="robots-txt"),
    path("sitemap.xml", views.sitemap_index, name="sitemap-index"),
    path("store/<uuid:store_id>/sitemap.xml", views.store_sitemap, name="store-sitemap"),
    path("store/<uuid:store_id>/", views.storefront_page, name="storefront-page"),
    path("store/<uuid:store_id>/<path:rest>", views.storefront_page, name="storefront-subpage"),
]

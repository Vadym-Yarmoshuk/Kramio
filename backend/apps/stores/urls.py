from django.urls import path

from backend.apps.catalog.attribute_api import store_attribute_detail, store_attributes
from backend.apps.checkout.email_preview_api import store_email_preview
from backend.apps.checkout.settings_api import (
    store_checkout_settings,
    store_shipping_method_detail,
    store_shipping_methods,
)
from backend.apps.discounts.api import store_discount_code_detail, store_discount_codes
from backend.apps.invoices.api import store_invoice_settings
from backend.apps.stores.api import store_detail, store_logo, stores

urlpatterns = [
    path("", stores, name="store-list-create"),
    path("<uuid:store_id>/", store_detail, name="store-detail"),
    path("<uuid:store_id>/logo/", store_logo, name="store-logo"),
    path(
        "<uuid:store_id>/checkout-settings/",
        store_checkout_settings,
        name="store-checkout-settings",
    ),
    path(
        "<uuid:store_id>/shipping-methods/",
        store_shipping_methods,
        name="store-shipping-methods",
    ),
    path(
        "<uuid:store_id>/shipping-methods/<uuid:method_id>/",
        store_shipping_method_detail,
        name="store-shipping-method-detail",
    ),
    path(
        "<uuid:store_id>/attributes/",
        store_attributes,
        name="store-attributes",
    ),
    path(
        "<uuid:store_id>/attributes/<uuid:attribute_id>/",
        store_attribute_detail,
        name="store-attribute-detail",
    ),
    path(
        "<uuid:store_id>/discount-codes/",
        store_discount_codes,
        name="store-discount-codes",
    ),
    path(
        "<uuid:store_id>/discount-codes/<uuid:discount_id>/",
        store_discount_code_detail,
        name="store-discount-code-detail",
    ),
    path(
        "<uuid:store_id>/email-preview/",
        store_email_preview,
        name="store-email-preview",
    ),
    path(
        "<uuid:store_id>/invoice-settings/",
        store_invoice_settings,
        name="store-invoice-settings",
    ),
]

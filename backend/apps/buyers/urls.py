from django.urls import path

from backend.apps.buyers.api import (
    account_address_detail,
    account_addresses,
    account_delete,
    account_export,
    account_login,
    account_logout,
    account_order_list,
    account_state,
    auth_callback,
    auth_handoff,
    auth_relay,
)

# Mounted under /api/v1/storefront/
storefront_urlpatterns = [
    path("auth/callback/", auth_callback, name="buyer-auth-callback"),
    # Plan U3.12: sign-in and account deletion for stores on their own domains.
    path("auth/handoff/", auth_handoff, name="buyer-auth-handoff"),
    path("auth/relay/", auth_relay, name="buyer-auth-relay"),
    path("stores/<uuid:store_id>/account/", account_state, name="buyer-account"),
    path("stores/<uuid:store_id>/account/login/", account_login, name="buyer-account-login"),
    path("stores/<uuid:store_id>/account/logout/", account_logout, name="buyer-account-logout"),
    path(
        "stores/<uuid:store_id>/account/orders/",
        account_order_list,
        name="buyer-account-orders",
    ),
    path("stores/<uuid:store_id>/account/export/", account_export, name="buyer-account-export"),
    path("stores/<uuid:store_id>/account/delete/", account_delete, name="buyer-account-delete"),
    path(
        "stores/<uuid:store_id>/account/addresses/",
        account_addresses,
        name="buyer-account-addresses",
    ),
    path(
        "stores/<uuid:store_id>/account/addresses/<uuid:address_id>/",
        account_address_detail,
        name="buyer-account-address-detail",
    ),
]

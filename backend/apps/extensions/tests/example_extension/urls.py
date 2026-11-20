from django.urls import path
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.extensions.tests.example_extension.apps import PUBLISH_NOTES
from backend.apps.stores.models import Store
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions


@api_view(["GET", "POST"])
@permission_classes(tenant_permissions(PUBLISH_NOTES))
def notes(request):
    """Reads are open to members; POST needs the extension's own capability."""
    tenant = current_tenant(request)
    if request.method == "POST":
        return Response({"published": True}, status=status.HTTP_201_CREATED)
    return Response(
        {
            "organization_id": str(tenant.organization_id),
            "stores": [
                str(pk) for pk in Store.objects.for_tenant(tenant).values_list("pk", flat=True)
            ],
        }
    )


urlpatterns = [path("notes/", notes, name="example-notes")]

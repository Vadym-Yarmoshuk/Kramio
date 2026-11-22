"""Tenant (organization) context, role capabilities, scoped querysets and plan-limit hooks.

Every merchant-panel API view gets its organization from here, never from the client:

    @api_view(["GET", "POST"])
    @permission_classes([TenantMember, allows(Capability.MANAGE_STORES)])
    def stores(request):
        tenant = current_tenant(request)
        queryset = Store.objects.for_tenant(tenant)
"""

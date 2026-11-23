from django.conf import settings
from django.utils.text import slugify
from rest_framework import serializers

from backend.apps.demo import mail as demo_mail
from backend.apps.organizations.models import Membership, Organization


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ("id", "name", "slug", "status", "created_at")
        read_only_fields = ("id", "status", "created_at")


class OrganizationCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    slug = serializers.SlugField(max_length=100, required=False, allow_blank=True)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Organization name is required.")
        return value

    def validate(self, attrs):
        slug = slugify(attrs.get("slug") or attrs["name"])
        if not slug:
            raise serializers.ValidationError(
                {"slug": "Provide a name or slug that produces a valid URL slug."}
            )
        attrs["slug"] = slug
        if Organization.objects.filter(slug=slug).exists():
            raise serializers.ValidationError({"slug": "This organization slug is already in use."})
        return attrs


INVITABLE_ROLES = tuple(
    (value, label) for value, label in Membership.Role.choices if value != Membership.Role.OWNER
)


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=INVITABLE_ROLES)

    def validate_email(self, value):
        value = value.strip().lower()
        # The public demo must not send invitations to real people.
        if settings.DEMO_MODE and not demo_mail.allowed(value):
            raise serializers.ValidationError("In the demo, invite only addresses at example.com.")
        return value


class InvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=32, max_length=128, trim_whitespace=True)


MANAGEABLE_MEMBER_STATUSES = (
    (Membership.Status.ACTIVE.value, Membership.Status.ACTIVE.label),
    (Membership.Status.SUSPENDED.value, Membership.Status.SUSPENDED.label),
)


class MembershipUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=INVITABLE_ROLES, required=False)
    status = serializers.ChoiceField(choices=MANAGEABLE_MEMBER_STATUSES, required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide a role or status to update.")
        return attrs


# Response shapes (OpenAPI documentation; the views build these dictionaries).


class InvitationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    expires_at = serializers.DateTimeField()
    created_at = serializers.DateTimeField()


class InvitationCreatedSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    expires_at = serializers.DateTimeField()
    invitation_url = serializers.URLField(help_text="Manual fallback; the link is also emailed.")
    email_queued = serializers.BooleanField()


class MemberSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    user_id = serializers.UUIDField()
    email = serializers.EmailField()
    display_name = serializers.CharField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    status = serializers.ChoiceField(choices=Membership.Status.choices)
    joined_at = serializers.DateTimeField(allow_null=True)
    can_manage = serializers.BooleanField()


class InvitationAcceptedSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()
    organization_name = serializers.CharField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)

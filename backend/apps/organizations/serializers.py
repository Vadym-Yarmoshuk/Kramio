from django.utils.text import slugify
from rest_framework import serializers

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
        return value.strip().lower()


class InvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=32, max_length=128, trim_whitespace=True)


class MembershipUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(
        choices=tuple(
            (value, label)
            for value, label in Membership.Role.choices
            if value != Membership.Role.OWNER
        ),
        required=False,
    )
    status = serializers.ChoiceField(
        choices=(Membership.Status.ACTIVE, Membership.Status.SUSPENDED),
        required=False,
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide a role or status to update.")
        return attrs

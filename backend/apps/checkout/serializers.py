import re

from rest_framework import serializers

POLISH_POSTAL_CODE = re.compile(r"^\d{2}-\d{3}$")
NIP_WEIGHTS = (6, 5, 7, 2, 3, 4, 5, 6, 7)


def valid_nip(value):
    """Polish tax ID (NIP): 10 digits with a mod-11 check digit."""
    if not re.fullmatch(r"\d{10}", value):
        return False
    digits = [int(char) for char in value]
    checksum = sum(weight * digit for weight, digit in zip(NIP_WEIGHTS, digits, strict=False)) % 11
    return checksum != 10 and checksum == digits[9]


class AddressSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    company = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    line1 = serializers.CharField(max_length=255)
    line2 = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=150)
    region = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    postal_code = serializers.CharField(max_length=32)
    country_code = serializers.CharField(max_length=2, default="PL")
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")

    def validate_country_code(self, value):
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise serializers.ValidationError("Use a two-letter country code, such as PL.")
        return value

    def validate(self, attrs):
        if attrs["country_code"] == "PL" and not POLISH_POSTAL_CODE.match(attrs["postal_code"]):
            raise serializers.ValidationError({"postal_code": "Use the format 00-000."})
        return attrs


class CheckoutSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    shipping_method = serializers.CharField(max_length=50, required=False, allow_blank=True)
    payment_method = serializers.CharField(max_length=50)
    shipping_address = AddressSerializer(required=False, allow_null=True)
    billing_address = AddressSerializer(required=False, allow_null=True)
    invoice_requested = serializers.BooleanField(default=False)
    buyer_tax_id = serializers.CharField(max_length=20, required=False, allow_blank=True)
    accept_terms = serializers.BooleanField()
    # Required when the cart has digital products (checked in place_order).
    accept_digital_delivery = serializers.BooleanField(default=False)
    discount_code = serializers.CharField(max_length=40, required=False, allow_blank=True)
    # For delivery methods with pickup points (parcel lockers): the point the buyer chose.
    pickup_point_id = serializers.CharField(max_length=64, required=False, allow_blank=True)
    # Signed-in buyers: keep the delivery (or billing) address in the account.
    save_address = serializers.BooleanField(default=False)

    def validate_email(self, value):
        return value.strip().lower()

    def validate_accept_terms(self, value):
        if value is not True:
            raise serializers.ValidationError("You must accept the store terms.")
        return value

    def validate(self, attrs):
        tax_id = re.sub(r"[\s-]", "", attrs.get("buyer_tax_id", ""))
        if attrs.get("invoice_requested") and tax_id:
            # PLACEHOLDER: only Polish NIP for now; EU VAT IDs need VIES validation.
            if not valid_nip(tax_id):
                raise serializers.ValidationError({"buyer_tax_id": "Enter a valid Polish NIP."})
        attrs["buyer_tax_id"] = tax_id
        return attrs


class DiscountCodeRequestSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)


class PaymentRetrySerializer(serializers.Serializer):
    payment_method = serializers.CharField(max_length=50)


class PaymentSimulationSerializer(serializers.Serializer):
    result = serializers.ChoiceField(choices=("succeeded", "failed"))

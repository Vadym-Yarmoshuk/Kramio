"""Move the Payment model from the checkout app to the payments app.

State only: the table (checkout_payment), its constraints and its index stay as they
are, so no data is copied and nothing is locked. checkout/0003 removes the model from
the checkout app's state. The content type is renamed so admin history and permissions
keep pointing at the model.
"""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def move_content_type(apps, schema_editor):
    content_type = apps.get_model("contenttypes", "ContentType")
    if not content_type.objects.filter(app_label="payments", model="payment").exists():
        content_type.objects.filter(app_label="checkout", model="payment").update(
            app_label="payments"
        )


def restore_content_type(apps, schema_editor):
    content_type = apps.get_model("contenttypes", "ContentType")
    if not content_type.objects.filter(app_label="checkout", model="payment").exists():
        content_type.objects.filter(app_label="payments", model="payment").update(
            app_label="checkout"
        )


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("checkout", "0002_checkoutsettings_shippingmethod"),
        ("orders", "0007_order_shipping_method_name_order_tax_rate_percent"),
        ("organizations", "0002_invitation"),
        ("contenttypes", "0002_remove_content_type_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name="Payment",
                    fields=[
                        (
                            "id",
                            models.UUIDField(
                                default=uuid.uuid4,
                                editable=False,
                                primary_key=True,
                                serialize=False,
                            ),
                        ),
                        ("provider", models.CharField(max_length=50)),
                        ("provider_reference", models.CharField(blank=True, max_length=255)),
                        (
                            "status",
                            models.CharField(
                                choices=[
                                    ("pending", "Pending"),
                                    ("paid", "Paid"),
                                    ("failed", "Failed"),
                                    ("cancelled", "Cancelled"),
                                    ("refunded", "Refunded"),
                                ],
                                default="pending",
                                max_length=20,
                            ),
                        ),
                        ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                        ("currency", models.CharField(max_length=3)),
                        ("paid_at", models.DateTimeField(blank=True, null=True)),
                        ("created_at", models.DateTimeField(auto_now_add=True)),
                        ("updated_at", models.DateTimeField(auto_now=True)),
                        (
                            "marked_paid_by",
                            models.ForeignKey(
                                blank=True,
                                null=True,
                                on_delete=django.db.models.deletion.PROTECT,
                                to=settings.AUTH_USER_MODEL,
                            ),
                        ),
                        (
                            "order",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.PROTECT,
                                related_name="payments",
                                to="orders.order",
                            ),
                        ),
                        (
                            "organization",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                to="organizations.organization",
                            ),
                        ),
                    ],
                    options={
                        "db_table": "checkout_payment",
                        "indexes": [
                            models.Index(
                                fields=["organization", "status", "created_at"],
                                name="checkout_pa_organiz_1f7f63_idx",
                            )
                        ],
                        "constraints": [
                            models.CheckConstraint(
                                condition=models.Q(("amount__gte", 0)),
                                name="payment_amount_nonnegative",
                            ),
                            models.UniqueConstraint(
                                condition=models.Q(("status", "pending")),
                                fields=("order",),
                                name="payment_one_pending_per_order",
                            ),
                        ],
                    },
                ),
            ],
            database_operations=[],
        ),
        migrations.RunPython(move_content_type, restore_content_type),
    ]

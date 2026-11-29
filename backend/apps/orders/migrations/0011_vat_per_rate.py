from decimal import Decimal

from django.db import migrations, models
from django.db.models import F, Sum

CENT = Decimal("0.01")


def backfill(apps, schema_editor):
    """Orders made before per-product rates had one rate: give their items that rate and
    the order a one-row VAT breakdown, as new orders have."""
    Order = apps.get_model("orders", "Order")
    OrderItem = apps.get_model("orders", "OrderItem")
    for order in Order.objects.filter(tax_breakdown=[]).iterator():
        OrderItem.objects.filter(order=order).update(tax_rate_percent=order.tax_rate_percent)
        if not order.tax_total:
            continue  # panel orders without VAT tracking keep an empty breakdown
        items = OrderItem.objects.filter(order=order).aggregate(
            total=Sum(F("unit_price") * F("quantity"))
        )["total"] or Decimal("0")
        gross = (items - order.discount_total + order.shipping_total).quantize(CENT)
        order.tax_breakdown = [
            {
                "rate": str(order.tax_rate_percent.quantize(CENT)),
                "gross": str(gross),
                "net": str(gross - order.tax_total),
                "vat": str(order.tax_total),
            }
        ]
        order.save(update_fields=["tax_breakdown"])


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0010_order_discount"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="tax_breakdown",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="tax_rate_percent",
            field=models.DecimalField(decimal_places=2, default=0, max_digits=5),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]

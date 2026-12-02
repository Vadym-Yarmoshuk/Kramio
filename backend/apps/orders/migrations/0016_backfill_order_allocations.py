"""Plan U3.6: orders reserved before allocations existed get them from order.warehouse.

Before this change an order reserved every physical line in its one warehouse. Shipping
and cancelling now work from the allocation rows, so open and shipped orders get one row
per physical variant in that warehouse. Cancelled and draft orders hold nothing.
"""

from django.db import migrations

HOLDING = ("confirmed", "processing", "shipped", "completed", "refunded")


def backfill(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    OrderItem = apps.get_model("orders", "OrderItem")
    OrderAllocation = apps.get_model("orders", "OrderAllocation")
    orders = Order.objects.filter(warehouse__isnull=False, status__in=HOLDING)
    for order in orders.iterator(chunk_size=500):
        quantities = {}
        for item in OrderItem.objects.filter(order=order, product_type="physical"):
            quantities[item.variant_id] = quantities.get(item.variant_id, 0) + item.quantity
        OrderAllocation.objects.bulk_create(
            [
                OrderAllocation(
                    organization_id=order.organization_id,
                    order_id=order.id,
                    warehouse_id=order.warehouse_id,
                    variant_id=variant_id,
                    quantity=quantity,
                )
                for variant_id, quantity in quantities.items()
            ],
            ignore_conflicts=True,
        )


class Migration(migrations.Migration):
    dependencies = [("orders", "0015_orderallocation")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]

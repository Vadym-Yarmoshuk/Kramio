"""Payment now lives in the payments app (see payments/0001). State only: the table
checkout_payment stays and belongs to payments.Payment."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("checkout", "0002_checkoutsettings_shippingmethod"),
        ("payments", "0001_move_payment_from_checkout"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[migrations.DeleteModel(name="Payment")],
            database_operations=[],
        ),
    ]

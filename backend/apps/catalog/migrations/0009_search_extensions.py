"""PostgreSQL extensions for product search (plan U2.9).

`pg_trgm` (typo tolerance) and `unaccent` (Polish letters) are "trusted" extensions since
PostgreSQL 13: the database owner can create them without superuser rights.
"""

from django.contrib.postgres.operations import TrigramExtension, UnaccentExtension
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0008_product_attributes_attribute_attributevalue_and_more"),
    ]

    operations = [
        TrigramExtension(),
        UnaccentExtension(),
    ]

"""Shared parts of the panel's bulk actions (plan U3.14).

A bulk action changes each selected item on its own: items that cannot take the change
stay as they are and appear in the answer with the reason. Every change goes through the
normal model save, so the activity log records it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rest_framework import serializers

MAX_ITEMS = 200


class BulkIdsField(serializers.ListField):
    """1 to 200 different IDs."""

    def __init__(self, **kwargs):
        super().__init__(
            child=serializers.UUIDField(), min_length=1, max_length=MAX_ITEMS, **kwargs
        )

    def to_internal_value(self, data):
        return list(dict.fromkeys(super().to_internal_value(data)))  # unique, in order


class SkippedSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField(help_text="Product name or order number")
    reason = serializers.CharField()


class BulkResultSerializer(serializers.Serializer):
    changed = serializers.IntegerField()
    skipped = SkippedSerializer(many=True)
    not_found = serializers.IntegerField(
        help_text="IDs that are not in this organization (not listed, so nothing leaks)"
    )


@dataclass
class BulkResult:
    changed: int = 0
    skipped: list[dict] = field(default_factory=list)
    not_found: int = 0

    def skip(self, item_id, title: str, reason: str) -> None:
        self.skipped.append({"id": item_id, "title": title, "reason": reason})

    def data(self) -> dict:
        return BulkResultSerializer(
            {"changed": self.changed, "skipped": self.skipped, "not_found": self.not_found}
        ).data

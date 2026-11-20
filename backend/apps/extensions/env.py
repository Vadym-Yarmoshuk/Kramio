"""Read KRAMIO_EXTENSIONS. No Django imports: settings.py imports this module."""

from __future__ import annotations

import os

ENV_VAR = "KRAMIO_EXTENSIONS"


def extension_apps_from_env(value: str | None = None) -> list[str]:
    """App modules from KRAMIO_EXTENSIONS (comma-separated), in order, without duplicates."""
    raw = os.getenv(ENV_VAR, "") if value is None else value
    seen: list[str] = []
    for item in raw.split(","):
        item = item.strip()
        if item and item not in seen:
            seen.append(item)
    return seen

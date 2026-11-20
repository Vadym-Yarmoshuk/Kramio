import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache():
    """Every test starts with an empty cache, so rate-limit counters never leak between
    tests (all test requests come from the same IP)."""
    cache.clear()
    yield
    cache.clear()

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True, scope="session")
def _test_client_host():
    """Django's test client uses the host "testserver"; HostMiddleware checks
    PLATFORM_HOSTS (ALLOWED_HOSTS is "*")."""
    from django.conf import settings

    if "testserver" not in settings.PLATFORM_HOSTS:
        settings.PLATFORM_HOSTS.append("testserver")


@pytest.fixture(autouse=True)
def _no_real_dns(monkeypatch):
    """Store domain checks never reach real DNS in tests; tests set the answers."""
    monkeypatch.setattr("backend.apps.domains.dns._resolve", lambda name, record_type: [])


@pytest.fixture(autouse=True)
def _clear_cache():
    """Every test starts with an empty cache, so rate-limit counters never leak between
    tests (all test requests come from the same IP)."""
    cache.clear()
    yield
    cache.clear()

import os

from celery import Celery
from celery.signals import beat_init, worker_process_init

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("commerce_platform")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


# Plan U2.5: tracing starts in every worker process (after the fork) and in Beat; it is
# off without OTEL_EXPORTER_OTLP_ENDPOINT.
@worker_process_init.connect(weak=False)
def _trace_worker(**_kwargs):
    from backend.apps.observability.tracing import init_for

    init_for("kramio-worker")


@beat_init.connect(weak=False)
def _trace_beat(**_kwargs):
    from backend.apps.observability.tracing import init_for

    init_for("kramio-beat")

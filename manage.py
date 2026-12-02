#!/usr/bin/env python
import os
import sys
from pathlib import Path


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    from backend.apps.observability.tracing import init_for

    init_for("kramio-web")  # off without OTEL_EXPORTER_OTLP_ENDPOINT (plan U2.5)

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()

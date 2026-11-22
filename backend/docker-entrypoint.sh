#!/bin/sh
# Container entrypoint for Django, the Celery worker and Celery Beat.
#
# Development extension hook: when KRAMIO_EXTENSIONS_REQUIREMENTS points to a
# requirements file of a mounted module (for example the Pro package, see
# docs/extensions.md), its Python packages are installed into the app's virtual
# environment before the command starts. Production images install them at build time.
set -e

if [ -n "${KRAMIO_EXTENSIONS_REQUIREMENTS:-}" ]; then
  if [ ! -f "$KRAMIO_EXTENSIONS_REQUIREMENTS" ]; then
    echo "KRAMIO_EXTENSIONS_REQUIREMENTS=$KRAMIO_EXTENSIONS_REQUIREMENTS: file not found" >&2
    exit 1
  fi
  uv pip install --quiet --python /app/.venv/bin/python -r "$KRAMIO_EXTENSIONS_REQUIREMENTS"
fi

exec "$@"

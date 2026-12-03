FROM ghcr.io/astral-sh/uv:0.13.12 AS uv

FROM python:3.14.10-slim AS base
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend
# Debian security fixes released after the base image, and no pip: uv installs every
# package, and pip's bundled libraries (urllib3, msgpack) are never used.
# fonts-dejavu-core: a font with Polish and other accented letters for invoice PDFs.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall --yes --quiet pip
WORKDIR /app
RUN useradd --create-home --uid 10001 appuser
COPY --chmod=0755 backend/docker-entrypoint.sh /usr/local/bin/kramio-entrypoint
ENTRYPOINT ["kramio-entrypoint"]
COPY pyproject.toml uv.lock ./

# Development image used by compose.yaml: includes the dev dependency group
# (pytest, mypy, ruff) so tests and checks run inside the container.
FROM base AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
COPY manage.py ./
COPY backend ./backend
# Writable by the app user: the entrypoint can add a mounted module's packages.
RUN chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "python", "manage.py", "runserver", "0.0.0.0:8000"]

# Production image (default target): runtime dependencies only. The uv cache stays out of
# the image. Code and packages stay owned by root, so the app cannot change them; it
# writes only collected static files and local media.
FROM base AS prod
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
COPY manage.py ./
COPY backend ./backend
RUN mkdir staticfiles media && chown appuser:appuser staticfiles media
USER appuser
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "gunicorn", "config.wsgi:application", "--chdir", "backend", "--bind", "0.0.0.0:8000"]

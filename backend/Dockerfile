FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM python:3.14.10-slim AS base
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend
WORKDIR /app
RUN useradd --create-home --uid 10001 appuser
COPY --chmod=0755 backend/docker-entrypoint.sh /usr/local/bin/kramio-entrypoint
ENTRYPOINT ["kramio-entrypoint"]
COPY pyproject.toml uv.lock ./

# Development image used by compose.yaml: includes the dev dependency group
# (pytest, mypy, ruff) so tests and checks run inside the container.
FROM base AS dev
RUN uv sync --locked
COPY manage.py ./
COPY backend ./backend
RUN chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "python", "manage.py", "runserver", "0.0.0.0:8000"]

# Production image (default target): runtime dependencies only.
FROM base AS prod
RUN uv sync --locked --no-dev
COPY manage.py ./
COPY backend ./backend
RUN chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "gunicorn", "config.wsgi:application", "--chdir", "backend", "--bind", "0.0.0.0:8000"]

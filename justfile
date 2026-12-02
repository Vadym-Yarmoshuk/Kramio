# Task runner for local development. Install `just`: https://just.systems
#   Windows: winget install Casey.Just   macOS: brew install just   any OS: uv tool install rust-just
# Every task runs inside Docker, so only Docker (and Node for e2e) is needed on the host.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

backend := "docker compose run --rm backend uv run --no-sync"
frontend := "docker compose run --rm --no-deps frontend"
# Ruff sees the whole repository (docs included), exactly like CI.
ruff := "docker compose run --rm --no-deps -v " + quote(justfile_directory() + ":/work") + " -w /work -e UV_PROJECT_ENVIRONMENT=/app/.venv backend uv run --no-sync ruff"

# List available tasks.
default:
    @just --list

# Build and start the whole stack in the background.
up:
    docker compose up -d --build

# Stop the stack (data volumes are kept).
down:
    docker compose down

# Follow the logs of one service, e.g. `just logs keycloak`.
logs service="backend":
    docker compose logs -f {{service}}

# Run all checks: lint, types and tests for backend and frontend.
check: lint typecheck test

# Lint the backend (Ruff) and the frontend (Oxlint).
lint:
    {{ruff}} check .
    {{ruff}} format --check .
    {{frontend}} npm run lint
    {{frontend}} npm run i18n:check
    {{frontend}} npm run theme:check

# Format the backend and apply safe lint fixes.
format:
    {{ruff}} format .
    {{ruff}} check --fix .

# Type-check the backend (mypy), validate the OpenAPI schema, type-check the frontend.
typecheck:
    {{backend}} mypy backend
    {{backend}} python manage.py spectacular --validate --fail-on-warn --file /tmp/openapi.yaml
    just api-types-check
    {{frontend}} npm run typecheck

# Fail when frontend/openapi.json does not match the code (CI runs the same check).
api-types-check:
    docker compose run --rm --no-deps -e KRAMIO_EXTENSIONS= -e KRAMIO_EXTENSIONS_REQUIREMENTS= -v {{quote(justfile_directory() + ":/work")}} backend sh -c 'set -e; uv run --no-sync python manage.py spectacular --validate --fail-on-warn --format openapi-json --file /tmp/openapi.json; if ! cmp -s /tmp/openapi.json /work/frontend/openapi.json; then echo API changed, run just api-types and commit the result. >&2; exit 1; fi'

# Run backend (pytest on PostgreSQL) and frontend (Vitest) tests. Extra args go to pytest.
test *args:
    {{backend}} pytest {{args}}
    {{frontend}} npm test
    {{frontend}} sh -c "npm run build && npm run bundle:check"

# Component catalogue (Storybook) with the White and Black themes: http://localhost:6006
storybook:
    docker compose --profile tools up storybook

# Local traces (plan U2.5): Jaeger at http://localhost:16686. Set
# OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318 in .env, then `just up` again.
traces:
    docker compose --profile tools up -d jaeger

# Backend tests with a coverage report.
coverage:
    {{backend}} pytest --cov --cov-report=term

# Regenerate the OpenAPI schema and the frontend API types after an API change.
# Modules are switched off, so a local Pro override never adds its endpoints to the Core.
api-types:
    docker compose run --rm --no-deps -e KRAMIO_EXTENSIONS= -e KRAMIO_EXTENSIONS_REQUIREMENTS= -v {{quote(justfile_directory() + ":/work")}} backend uv run --no-sync python manage.py spectacular --validate --fail-on-warn --format openapi-json --file /work/frontend/openapi.json
    {{frontend}} npm run api:generate

# Check that every model change has a migration.
migrations-check:
    {{backend}} python manage.py makemigrations --check --dry-run

# Create migrations after a model change.
makemigrations:
    {{backend}} python manage.py makemigrations

# Create or replace the demo shop (a coffee roastery) and the demo account
# demo@example.com / kramio-demo. `just seed-demo --owner you@example.com` gives the
# demo organization to your own account instead.
seed-demo *args:
    {{backend}} python manage.py seed_demo {{args}}

# Open a Django shell.
shell:
    {{backend}} python manage.py shell

# End-to-end tests (Playwright on the host, against the running stack: `just up` first).
e2e:
    cd frontend; npm ci; npx playwright install chromium; npx playwright test

# Visual tests of the Storybook stories in both themes (plan U3.21). They run in the
# official Playwright image, like CI, so the screenshots match; the tag follows
# @playwright/test. `visual-update` accepts intended changes (commit the new images).
playwright_image := "mcr.microsoft.com/playwright:v1.65.1-noble"
visual_run := "docker run --rm --ipc=host -v " + quote(justfile_directory() + "/frontend:/app") + " -v kramio_visual_node_modules:/app/node_modules -w /app " + playwright_image + " sh -c"

visual *args:
    {{visual_run}} "npm ci --no-audit --no-fund && npm run build-storybook && npx playwright test -c playwright.visual.config.ts {{args}}"

visual-update:
    {{visual_run}} "npm ci --no-audit --no-fund && npm run build-storybook && npx playwright test -c playwright.visual.config.ts --update-snapshots"

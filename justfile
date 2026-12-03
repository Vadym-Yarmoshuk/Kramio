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

# Helm chart (plan U2.16): lint with both value sets, Kubernetes schema check of the
# rendered manifests, and the service versions against compose.yaml. Runs in Docker.
helm_run := "docker run --rm -v " + quote(justfile_directory() + ":/work") + " -w /work alpine/helm:4.3.2"
kubeconform := "docker run --rm -i ghcr.io/yannh/kubeconform:v0.7.0 -strict -summary -"

helm-check:
    {{helm_run}} lint deploy/helm/kramio --strict -f deploy/helm/kind/values.yaml
    {{helm_run}} lint deploy/helm/kramio --strict -f deploy/helm/kramio/ci/external-values.yaml
    {{helm_run}} template kramio deploy/helm/kramio -f deploy/helm/kind/values.yaml | {{kubeconform}}
    {{helm_run}} template kramio deploy/helm/kramio -f deploy/helm/kramio/ci/external-values.yaml | {{kubeconform}}
    docker run --rm -v {{quote(justfile_directory() + ":/work")}} -w /work --entrypoint sh alpine/helm:4.3.2 deploy/helm/check-guards.sh
    docker compose run --rm --no-deps -v {{quote(justfile_directory() + ":/work")}} -w /work -e UV_PROJECT_ENVIRONMENT=/app/.venv backend uv run --no-sync python scripts/chart_images.py

# Local Kubernetes cluster (kind) with the chart, images built here: https://kramio.localhost
# and https://shop.kramio.localhost (Caddy's local CA). Needs kind, kubectl and helm;
# docs/guides/kubernetes.md. `kind-deploy` again after a change; `kind-down` removes all.
kind-up:
    kind create cluster --config deploy/helm/kind/cluster.yaml
    just kind-deploy

kind-deploy:
    docker build -f backend/Dockerfile --target prod -t kramio-backend:k8s .
    docker build -f deploy/web/Dockerfile --build-context web=deploy/web -t kramio-web:k8s frontend
    kind load docker-image kramio-backend:k8s kramio-web:k8s --name kramio
    kubectl --context kind-kramio apply -f deploy/helm/kind/namespace.yaml
    helm --kube-context kind-kramio upgrade --install kramio deploy/helm/kramio --namespace kramio -f deploy/helm/kind/values.yaml --wait --timeout 12m
    kubectl --context kind-kramio --namespace kramio rollout restart deploy/kramio-backend deploy/kramio-worker deploy/kramio-beat deploy/kramio-web
    kubectl --context kind-kramio --namespace kramio rollout status deploy/kramio-web --timeout 5m
    helm --kube-context kind-kramio test kramio --namespace kramio --logs

kind-down:
    kind delete cluster --name kramio

# Visual tests of the Storybook stories in both themes (plan U3.21). They run in the
# official Playwright image, like CI, so the screenshots match; the tag follows
# @playwright/test. `visual-update` accepts intended changes (commit the new images).
playwright_image := "mcr.microsoft.com/playwright:v1.65.1-noble"
visual_run := "docker run --rm --ipc=host -v " + quote(justfile_directory() + "/frontend:/app") + " -v kramio_visual_node_modules:/app/node_modules -w /app " + playwright_image + " sh -c"

visual *args:
    {{visual_run}} "npm ci --no-audit --no-fund && npm run build-storybook && npx playwright test -c playwright.visual.config.ts {{args}}"

visual-update:
    {{visual_run}} "npm ci --no-audit --no-fund && npm run build-storybook && npx playwright test -c playwright.visual.config.ts --update-snapshots"

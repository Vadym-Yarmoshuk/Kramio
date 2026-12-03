# Kubernetes (Helm chart)

The chart `deploy/helm/kramio` installs Kramio on a Kubernetes cluster (plan U2.16). One
release runs:

| Component | Kind | Notes |
|---|---|---|
| `backend` | Deployment + Service | Django on gunicorn; 2 replicas, PodDisruptionBudget, optional HPA |
| `worker` | Deployment | Celery worker; optional HPA |
| `beat` | Deployment | Celery beat; always 1 replica, `Recreate` |
| `migrate-<revision>` | Job | `migrate` and the default groups, once per Helm revision |
| `web` | Deployment + 2 Services | Caddy with the built panel and storefront: TLS, the only public entrance |
| `postgresql`, `rabbitmq`, `object-storage` | StatefulSet | Optional, one replica, own volume |
| `valkey` | Deployment | Optional, a cache without persistence |
| `keycloak` | Deployment | Optional; imports both realms at the first start |
| `mailpit` | Deployment | Optional, for a demo or a test |

The cluster needs Kubernetes 1.29 or later and a default StorageClass. The chart is
tested with Helm 4 (CI and `just kind-up`) on Kubernetes 1.37 (kind).

## Images

| Image | Built from | Contents |
|---|---|---|
| `ghcr.io/<owner>/kramio-backend` | `backend/Dockerfile`, target `prod` | Django, Celery worker and beat |
| `ghcr.io/<owner>/kramio-web` | `deploy/web/Dockerfile` | Caddy and the built frontend; `deploy/web/Caddyfile` |

Both run as user 10001 without root. The **Images** workflow builds, scans and publishes
them ([releases and images](releasing.md)). By default the chart uses the tag of its
`appVersion`. Set `backendImage.tag` and `webImage.tag` to `edge` to follow `main`.

## Install

A release tag publishes the chart in GHCR as an OCI artifact:

```sh
helm install kramio oci://ghcr.io/<owner>/charts/kramio --version 1.2.3 \
  --namespace kramio --create-namespace -f my-values.yaml
```

From a checkout, use `deploy/helm/kramio` in place of the OCI address.

The smallest `my-values.yaml`:

```yaml
domain: app.example.com          # merchant panel, API, Keycloak under /auth
shopDomain: shop.example.com     # storefront
acmeEmail: you@example.com
secrets:
  djangoSecretKey: "<50+ random characters>"
  oidcClientSecret: "<random>"
  buyerOidcClientSecret: "<random>"
  postgresPassword: "<random, URL-safe>"
  rabbitmqPassword: "<random, URL-safe>"
  storageAccessKey: "<random>"
  storageSecretKey: "<random>"
  keycloakDbPassword: "<random>"
  keycloakAdminPassword: "<random>"
config:
  email: { host: smtp.example.com, user: kramio }
```

Generate each secret with, for example, `openssl rand -hex 32`. Do not keep secrets in a
values file in Git. Two better ways:

- `--set-file` or `--set` at install time from your secret store;
- your own Secret (External Secrets, Sealed Secrets, SOPS) and `secrets.existingSecret`.
  It needs the keys named in brackets in `values.yaml`, for example `DJANGO_SECRET_KEY`.

Then:

1. Point the A/AAAA records of both names at the external address of the Service
   `<release>-kramio-web-public` (`kubectl get svc`).
2. Wait until the pods are ready. Caddy gets the Let's Encrypt certificates at the first
   visit (ports 80 and 443 must be reachable from the internet).
3. Run `helm test <release>`. It checks the public sites through Caddy, the closed paths
   and, with NetworkPolicy on, that only Caddy reaches the backend.

`helm upgrade` makes a new migration Job. The backend, worker and beat pods wait in the
init container `wait-for-migrations` until `migrate --check` passes, so new code never
runs on an old schema.

## Managed services

Defaults run every data service in the cluster with one replica: fine for a small shop,
a demo or a test. In production at scale, use managed services:

| Service | Turn off | Then set |
|---|---|---|
| PostgreSQL | `postgresql.enabled: false` | `externalDatabase.*`; `POSTGRES_PASSWORD` |
| RabbitMQ | `rabbitmq.enabled: false` | `secrets.brokerUrl` (`CELERY_BROKER_URL`) |
| Valkey or Redis | `valkey.enabled: false` | `secrets.cacheUrl` (`REDIS_URL`) |
| S3 storage | `objectStorage.enabled: false` | `externalObjectStorage.*`; the access keys |
| Keycloak | `keycloak.enabled: false` | `externalKeycloak.*`; import `files/keycloak/*.json` into your Keycloak |

`deploy/helm/kramio/ci/external-values.yaml` is a full example (CI checks it, but does not
install it).

The in-cluster Keycloak uses its own database `keycloak` in the same PostgreSQL. An init
script makes it when the volume is empty. With `postgresql.enabled: false`, make the
database and the user yourself and set `keycloak.database.*`.

## Security

- Every pod meets the **restricted** Pod Security level: no root, no capabilities, no
  privilege escalation, `RuntimeDefault` seccomp. CI installs the chart in a namespace that
  enforces it.
- Kramio's containers have a read-only root file system; `/tmp` is an `emptyDir`.
- Caddy listens on ports 80 and 443 without root and without `NET_BIND_SERVICE`: the pod
  sets the safe sysctl `net.ipv4.ip_unprivileged_port_start=0`.
- No pod mounts a Kubernetes API token.
- The backend pods get only their own secrets. The Keycloak admin and database passwords
  reach only Keycloak and PostgreSQL.
- NetworkPolicy (`networkPolicy.enabled`, on by default): every pod of the release accepts
  connections only from the pods that use it. Only Caddy is open. Egress stays open
  (SMTP, payment providers, webhooks, DNS checks of store domains). The rules need a CNI
  that enforces them (Calico, Cilium, kindnet on a recent kernel). To let Prometheus read
  the metrics, add its namespace or pods to `networkPolicy.metricsFrom`.
- The admin consoles are not public. Use `kubectl port-forward` (the chart's NOTES print
  the commands). For the Django admin send `Host: localhost`: other names are refused.

## Scaling and limits

- `backend.replicas` and `worker.replicas`, or the HPAs (`*.autoscaling.enabled`; they
  need metrics-server).
- `web.replicas` above 1 needs a `ReadWriteMany` volume (`web.persistence.accessModes`).
  All Caddy replicas then share the certificates and the ACME account.
- Keycloak runs with one replica and a local cache. More replicas need Keycloak's cluster
  cache (a headless Service and DNS_PING); the chart does not set that up.
- The in-cluster PostgreSQL has no replication and no backups. Back up its volume, or
  use a managed database. Volumes of the StatefulSets and Caddy's certificate volume stay
  after `helm uninstall`.

## Store domains

Stores' own domains (plan U3.12) work as in Docker Compose: the merchant's CNAME points
at `customDomainTarget` (or `shopDomain`), Caddy asks the backend before it gets a
certificate (on-demand TLS). See [Store domains](custom-domains.md).

## Local cluster (kind)

Install [kind](https://kind.sigs.k8s.io/), `kubectl` and Helm. Then:

```sh
just kind-up       # cluster, images built here, the chart, helm test
just kind-deploy   # again after a change
just kind-down     # delete the cluster
```

Open https://kramio.localhost (panel) and https://shop.kramio.localhost (storefront).
Caddy uses its local CA there, so the browser warns about the certificate. The values are
in `deploy/helm/kind/values.yaml`; all secrets there are for local tests only. The
namespace enforces the restricted Pod Security level, like CI.

Notes for Docker Desktop on Windows (WSL2):

- The WSL2 kernel can still use cgroup v1. Since Kubernetes 1.35 the kubelet stops on it
  by default; `deploy/helm/kind/cluster.yaml` lets the local cluster run anyway.
- kindnet cannot enforce NetworkPolicy on that kernel, so the local values turn off that
  part of `helm test`. CI runs it.
- Ports 80 and 443 of the host must be free.

## Checks

`just helm-check` runs `helm lint` with two value sets, checks the rendered manifests
against the Kubernetes schemas (kubeconform), and compares the service images with
`compose.yaml` (`scripts/chart_images.py`). The **Helm chart** workflow runs the same
checks, then installs the chart in kind and runs `helm test`. The chart's `version` and
`appVersion` move with the project version ([releases](releasing.md)).

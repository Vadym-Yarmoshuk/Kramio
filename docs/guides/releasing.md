# Releases and container images

The **Images** workflow (`.github/workflows/images.yml`) builds two production images:

- `kramio-backend` (`backend/Dockerfile`, target `prod`): Django (gunicorn), the Celery
  worker and Celery Beat; only the command differs;
- `kramio-web` (`deploy/web/Dockerfile`): Caddy with the built panel and storefront.

A release tag also publishes the Helm chart ([Kubernetes](kubernetes.md)).

## What happens when

| Event | Build and scan | Image tags in GHCR | GitHub Release |
|---|---|---|---|
| Pull request that changes the backend, the frontend or an image | yes | none (nothing is pushed) | no |
| Push to `main` | yes | `edge`, `sha-<commit>` | no |
| Tag `v1.2.3` | yes | `1.2.3`, `1.2`, `latest`; chart `charts/kramio:1.2.3` | yes |
| Tag `v1.2.3-rc.1` (pre-release) | yes | `1.2.3-rc.1` | yes, marked as pre-release |

The images are `ghcr.io/<owner>/kramio-backend` and `ghcr.io/<owner>/kramio-web`, the chart
`oci://ghcr.io/<owner>/charts/kramio` (owner in lower case).

Every build:

- fails on a critical or high vulnerability that has a fix (Trivy). Exceptions go to
  `.trivyignore.yaml`, each with a reason and an end date;
- makes an SBOM (CycloneDX), kept as a workflow artifact and attached to the release.

Pushed images also get:

- a BuildKit SBOM and provenance attestation in the registry;
- a GitHub build attestation. Check it with
  `gh attestation verify oci://ghcr.io/<owner>/kramio-backend:1.2.3 --owner <owner>`;
- a full Trivy report (all severities) in the repository's **Security** tab.

## Make a release

Versions follow [Semantic Versioning](https://semver.org/): a breaking change of the API,
settings or extension points raises the major version; a new feature raises the minor
version; a fix raises the patch version.

1. On a release branch, set the same version in `pyproject.toml` (`version`),
   `frontend/package.json` (`version`) and `deploy/helm/kramio/Chart.yaml` (`version` and
   `appVersion`).
2. In `CHANGELOG.md`, rename `## [Unreleased]` to `## [1.2.3] — YYYY-MM-DD` and add a new,
   empty `## [Unreleased]` section above it.
3. Check the notes: `python scripts/release_notes.py v1.2.3`. It fails when a version or the
   dated section is missing.
4. Merge the pull request. Then tag the merge commit on `main` and push the tag:

   ```sh
   git switch main && git pull
   git tag -a v1.2.3 -m "Kramio 1.2.3"
   git push origin v1.2.3
   ```

5. The workflow checks the tag again before it pushes anything. Then it publishes the
   images, then the chart, then the release with the CHANGELOG section, the `docker pull`
   and `helm install` commands and the SBOMs.

If the workflow fails, fix the cause on a new branch. Then delete the tag
(`git push --delete origin v1.2.3`, `git tag -d v1.2.3`) and tag again. Never move a tag
that already has a release: make a new patch version instead.

## First push to GHCR

After the first push, open the package settings on GitHub (**Packages → kramio-backend**,
then **kramio-web** and **charts/kramio**). Check that the visibility is what you want
(public for an open-source Core) and that the package is linked to the repository.

## Use the image

```sh
docker pull ghcr.io/<owner>/kramio-backend:1.2
```

Pin a full version (`1.2.3`) or the image digest in production. `edge` follows `main` and
is for test servers only. The [deployment guide](deployment.md) lists the settings and the
processes that the image needs.

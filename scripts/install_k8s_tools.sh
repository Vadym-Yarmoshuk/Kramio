#!/usr/bin/env bash
# Install Helm ($HELM_VERSION, e.g. v4.3.2) and, when $KIND_VERSION is set, kind on a Linux
# CI runner. Each download is checked against the SHA-256 sum its project publishes.
set -euo pipefail
: "${HELM_VERSION:?set HELM_VERSION}"
work=$(mktemp -d)

archive="helm-${HELM_VERSION}-linux-amd64.tar.gz"
curl -fsSL -o "$work/$archive" "https://get.helm.sh/$archive"
curl -fsSL -o "$work/$archive.sha256sum" "https://get.helm.sh/$archive.sha256sum"
(cd "$work" && sha256sum --check "$archive.sha256sum")
tar -xzf "$work/$archive" -C "$work" linux-amd64/helm
sudo install -m 0755 "$work/linux-amd64/helm" /usr/local/bin/helm
helm version --short

if [ -n "${KIND_VERSION:-}" ]; then
  base="https://kind.sigs.k8s.io/dl/${KIND_VERSION}/kind-linux-amd64"
  curl -fsSL -o "$work/kind-linux-amd64" "$base"
  curl -fsSL -o "$work/kind-linux-amd64.sha256sum" "$base.sha256sum"
  (cd "$work" && sha256sum --check kind-linux-amd64.sha256sum)
  sudo install -m 0755 "$work/kind-linux-amd64" /usr/local/bin/kind
  kind version
fi

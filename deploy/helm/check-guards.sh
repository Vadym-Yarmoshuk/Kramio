#!/bin/sh
# Guards of the Helm chart that the schemas cannot see (`just helm-check`, CI).
# Run from the repository root with helm on the PATH.
set -eu
chart=deploy/helm/kramio
failed=0
fail() { echo "FAIL $*" >&2; failed=1; }

# Without the public names and the secrets the chart must not render at all.
if helm template kramio "$chart" >/dev/null 2>&1; then
  fail "the chart renders without domain and secrets"
fi

for values in deploy/helm/kind/values.yaml "$chart/ci/external-values.yaml"; do
  for template in backend.yaml worker.yaml migrations.yaml; do
    rendered=$(helm template kramio "$chart" -f "$values" -s "templates/$template")
    # The app pods never see Keycloak's admin or database password.
    for secret in KEYCLOAK_ADMIN_PASSWORD KEYCLOAK_DB_PASSWORD; do
      if echo "$rendered" | grep -q "$secret"; then
        fail "$template ($values) gets $secret"
      fi
    done
    # Probes and Caddy's question use these names; any other host gets 400 from Django.
    if [ "$template" = backend.yaml ] && ! echo "$rendered" | grep -q "value: localhost"; then
      fail "backend probes do not send Host: localhost"
    fi
  done
  # Only the public Service of Caddy may leave the cluster.
  services=$(helm template kramio "$chart" -f "$values" | awk '/^kind: Service$/{s=1} s&&/^  type: (LoadBalancer|NodePort)/{print; s=0} /^---/{s=0}')
  if [ "$(echo "$services" | grep -c type)" != 1 ]; then
    fail "expected exactly one LoadBalancer or NodePort Service ($values): $services"
  fi
done

[ "$failed" = 0 ] && echo "Chart guards pass."
exit "$failed"

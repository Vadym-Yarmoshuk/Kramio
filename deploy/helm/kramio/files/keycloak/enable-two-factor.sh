#!/usr/bin/env bash
# Plan U2.14: add the "kramio browser" sign-in flow and the `amr` claim to an existing
# panel realm. A new realm gets both from commerce-platform-realm.json; Keycloak imports
# that file only when the realm does not exist yet.
#
# Run it inside the Keycloak container (the admin password comes from its environment):
#   docker compose exec keycloak bash /opt/keycloak/data/import/enable-two-factor.sh \
#     [realm] [panel-client-id]
# Safe to run again: it stops when the realm already uses the flow.
set -euo pipefail

REALM="${1:-commerce-platform}"
CLIENT_ID="${2:-commerce-platform-bff}"
FLOW="kramio browser"
K=/opt/keycloak/bin/kcadm.sh

# Production images serve Keycloak under a path (KC_HTTP_RELATIVE_PATH, for example /auth).
$K config credentials --server "http://localhost:8080${KC_HTTP_RELATIVE_PATH:-}" --realm master \
  --user "${KC_BOOTSTRAP_ADMIN_USERNAME:-$KEYCLOAK_ADMIN}" \
  --password "${KC_BOOTSTRAP_ADMIN_PASSWORD:-$KEYCLOAK_ADMIN_PASSWORD}" >/dev/null

if [ "$($K get "realms/$REALM" --fields browserFlow --format csv --noquotes)" = "$FLOW" ]; then
  echo "$REALM already signs in with the flow \"$FLOW\"; nothing to do."
  exit 0
fi
if $K get authentication/flows -r "$REALM" --fields alias | grep -q "\"$FLOW\""; then
  echo "A stopped run left the flow \"$FLOW\" in $REALM. Delete it in the admin console" >&2
  echo "(Authentication > Flows), then run this script again." >&2
  exit 1
fi

path() { printf '%s' "$1" | sed 's/ /%20/g'; }

# Adds an authenticator to a flow and prints the new execution ID.
add_step() { # flow provider requirement
  local id
  id=$($K create "authentication/flows/$(path "$1")/executions/execution" -r "$REALM" \
    -s provider="$2" -i)
  $K update "authentication/flows/$(path "$1")/executions" -r "$REALM" \
    -b "{\"id\":\"$id\",\"requirement\":\"$3\"}"
  printf '%s' "$id"
}

add_subflow() { # parent alias requirement
  local id
  # `-i` would print the new flow's ID; the requirement belongs to its execution.
  $K create "authentication/flows/$(path "$1")/executions/flow" -r "$REALM" \
    -s alias="$2" -s type=basic-flow -s provider=registration-page-form >/dev/null
  id=$($K get "authentication/flows/$(path "$1")/executions" -r "$REALM" \
    --fields id,displayName --format csv --noquotes | grep ",$2\$" | cut -d, -f1)
  $K update "authentication/flows/$(path "$1")/executions" -r "$REALM" \
    -b "{\"id\":\"$id\",\"requirement\":\"$3\"}"
}

# The `amr` value of a step, kept for 10 hours (the default SSO session length).
reference() { # execution alias value
  $K create "authentication/executions/$1/config" -r "$REALM" -s alias="$2" \
    -s "config.\"default.reference.value\"=$3" \
    -s 'config."default.reference.maxAge"=36000' >/dev/null
}

$K create authentication/flows -r "$REALM" -s alias="$FLOW" -s providerId=basic-flow \
  -s topLevel=true -s builtIn=false \
  -s 'description=Password, then an authenticator app, a security key or a passkey.' >/dev/null
add_step "$FLOW" auth-cookie ALTERNATIVE >/dev/null
add_step "$FLOW" identity-provider-redirector ALTERNATIVE >/dev/null
add_subflow "$FLOW" "kramio forms" ALTERNATIVE
reference "$(add_step "kramio forms" auth-username-password-form REQUIRED)" "kramio password" pwd
add_subflow "kramio forms" "kramio second factor" CONDITIONAL
add_step "kramio second factor" conditional-user-configured REQUIRED >/dev/null
reference "$(add_step "kramio second factor" auth-otp-form ALTERNATIVE)" \
  "kramio authenticator app" otp
reference "$(add_step "kramio second factor" webauthn-authenticator ALTERNATIVE)" \
  "kramio security key" hwk

CLIENT=$($K get clients -r "$REALM" -q clientId="$CLIENT_ID" --fields id --format csv --noquotes)
$K create "clients/$CLIENT/protocol-mappers/models" -r "$REALM" -s name=amr \
  -s protocol=openid-connect -s protocolMapper=oidc-amr-mapper \
  -s 'config."id.token.claim"=true' -s 'config."access.token.claim"=false' >/dev/null

$K update "realms/$REALM" -s browserFlow="$FLOW"
echo "Two-step verification is ready in $REALM (client $CLIENT_ID)."

# Kramio web image (plan U2.16): the built panel and storefront behind Caddy
# (deploy/web/Caddyfile). Build context: frontend/; the Caddyfile comes from the `web`
# context:
#
#   docker build -f deploy/web/Dockerfile --build-context web=deploy/web -t kramio-web frontend
#
# Runs as a non-root user. Docker lets containers bind ports 80 and 443 without root; the
# Helm chart sets the same with the pod sysctl net.ipv4.ip_unprivileged_port_start.
FROM node:26.14.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_APP_NAME=Kramio
ARG VITE_DEMO_MODE=0
ARG VITE_DEMO_EMAIL=demo@example.com
ARG VITE_DEMO_PASSWORD=kramio-demo
ENV VITE_APP_NAME=$VITE_APP_NAME VITE_DEMO_MODE=$VITE_DEMO_MODE \
    VITE_DEMO_EMAIL=$VITE_DEMO_EMAIL VITE_DEMO_PASSWORD=$VITE_DEMO_PASSWORD
RUN npm run build

# Caddy rebuilt from the same release with patched Go modules, when the release ships a
# module with a known vulnerability (the Trivy gate fails otherwise). Remove a --replace
# line when a Caddy release includes that version. Check: `caddy build-info`.
FROM caddy:2.11.9-builder-alpine AS caddy
RUN xcaddy build v2.11.9 --output /usr/bin/caddy \
    --replace golang.org/x/net=golang.org/x/net@v0.62.0

FROM caddy:2.11.9-alpine
# Alpine security fixes released after the Caddy image. CI passes the date, so the upgrade
# runs again every day, not from the build cache.
ARG PACKAGES_REFRESHED=unset
COPY --from=caddy /usr/bin/caddy /usr/bin/caddy
# The binary comes with the file capability cap_net_bind_service. A container without
# capabilities and with no_new_privs (Kubernetes: drop ALL, allowPrivilegeEscalation
# false) cannot start such a binary at all, so it goes. Ports 80 and 443 still work:
# Docker allows them to every user, and the Helm chart sets the same sysctl.
RUN echo "packages refreshed: ${PACKAGES_REFRESHED}" && apk upgrade --no-cache \
    && apk add --no-cache --virtual .caps libcap-utils \
    && setcap -r /usr/bin/caddy \
    && apk del .caps \
    && adduser -D -H -u 10001 caddy \
    && mkdir -p /data/caddy /config/caddy \
    && chown -R caddy:caddy /data /config
COPY --from=build /app/dist /srv/app
COPY --from=web Caddyfile /etc/caddy/Caddyfile
USER 10001:10001
EXPOSE 80 443 443/udp 2020 8090

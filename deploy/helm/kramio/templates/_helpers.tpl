{{/* Names and labels. */}}
{{- define "kramio.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "kramio.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/* The name of a component's resources: (list $ "backend"). */}}
{{- define "kramio.component" -}}
{{- $root := index . 0 }}
{{- printf "%s-%s" (include "kramio.fullname" $root) (index . 1) | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "kramio.selectorLabels" -}}
{{- $root := index . 0 }}
app.kubernetes.io/name: {{ include "kramio.name" $root }}
app.kubernetes.io/instance: {{ $root.Release.Name }}
app.kubernetes.io/component: {{ index . 1 }}
{{- end }}

{{- define "kramio.labels" -}}
{{- $root := index . 0 }}
helm.sh/chart: {{ printf "%s-%s" $root.Chart.Name $root.Chart.Version | replace "+" "_" }}
{{ include "kramio.selectorLabels" . }}
app.kubernetes.io/version: {{ $root.Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ $root.Release.Service }}
app.kubernetes.io/part-of: kramio
{{- end }}

{{/* Pod labels: the common ones plus podLabels. */}}
{{- define "kramio.podLabels" -}}
{{ include "kramio.labels" . }}
{{- $root := index . 0 }}
{{- with $root.Values.podLabels }}
{{ toYaml . }}
{{- end }}
{{- end }}

{{- define "kramio.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "kramio.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{- define "kramio.secretName" -}}
{{- default (include "kramio.fullname" .) .Values.secrets.existingSecret }}
{{- end }}

{{- define "kramio.backendImage" -}}
{{- printf "%s:%s" .Values.backendImage.repository (default .Chart.AppVersion .Values.backendImage.tag) }}
{{- end }}

{{- define "kramio.webImage" -}}
{{- printf "%s:%s" .Values.webImage.repository (default .Chart.AppVersion .Values.webImage.tag) }}
{{- end }}

{{/*
Restricted Pod Security: every pod and container of the chart meets it. Kramio's images
run as uid 10001 (named users cannot be checked by runAsNonRoot, hence the number);
other images pass their own uid and gid: (list $ 999 999).
*/}}
{{- define "kramio.podSecurityContext" -}}
{{- $uid := 10001 }}
{{- $gid := 10001 }}
{{- if kindIs "slice" . }}{{ $uid = index . 1 }}{{ $gid = index . 2 }}{{ end }}
runAsNonRoot: true
runAsUser: {{ $uid }}
runAsGroup: {{ $gid }}
fsGroup: {{ $gid }}
fsGroupChangePolicy: OnRootMismatch
seccompProfile:
  type: RuntimeDefault
{{- end }}

{{- define "kramio.containerSecurityContext" -}}
allowPrivilegeEscalation: false
capabilities:
  drop: [ALL]
{{- end }}

{{/* Addresses of the services, in the cluster or external. */}}
{{- define "kramio.postgresHost" -}}
{{- if .Values.postgresql.enabled }}{{ include "kramio.component" (list . "postgresql") }}{{ else }}{{ required "externalDatabase.host is required with postgresql.enabled=false" .Values.externalDatabase.host }}{{ end }}
{{- end }}

{{- define "kramio.keycloakAddress" -}}
{{- if .Values.keycloak.enabled }}{{ include "kramio.component" (list . "keycloak") }}:8080{{ else }}{{ .Values.externalKeycloak.address }}{{ end }}
{{- end }}

{{- define "kramio.emailHost" -}}
{{- if .Values.config.email.host }}{{ .Values.config.email.host }}{{ else if .Values.mailpit.enabled }}{{ include "kramio.component" (list . "mailpit") }}{{ end }}
{{- end }}

{{/*
The environment of every backend container (API, worker, beat, migrations): settings
from the ConfigMap, secrets one by one, so a pod never sees the Keycloak admin or
database passwords.
*/}}
{{- define "kramio.backendEnv" -}}
envFrom:
  - configMapRef:
      name: {{ include "kramio.component" (list . "config") }}
  {{- with .Values.extraEnvFrom }}
  {{- toYaml . | nindent 2 }}
  {{- end }}
env:
  {{- range $env, $required := dict "DJANGO_SECRET_KEY" true "OIDC_CLIENT_SECRET" true "BUYER_OIDC_CLIENT_SECRET" true "POSTGRES_PASSWORD" true "OBJECT_STORAGE_ACCESS_KEY" true "OBJECT_STORAGE_SECRET_KEY" true "EMAIL_HOST_PASSWORD" false "METRICS_TOKEN" false "SENTRY_DSN" false }}
  - name: {{ $env }}
    valueFrom:
      secretKeyRef:
        name: {{ include "kramio.secretName" $ }}
        key: {{ $env }}
        {{- if not $required }}
        optional: true
        {{- end }}
  {{- end }}
  {{- if .Values.rabbitmq.enabled }}
  - name: RABBITMQ_PASSWORD
    valueFrom:
      secretKeyRef:
        name: {{ include "kramio.secretName" . }}
        key: RABBITMQ_PASSWORD
  # Kubernetes puts in the password defined just above.
  - name: CELERY_BROKER_URL
    value: amqp://{{ .Values.rabbitmq.username }}:$(RABBITMQ_PASSWORD)@{{ include "kramio.component" (list . "rabbitmq") }}:5672//
  {{- else }}
  - name: CELERY_BROKER_URL
    valueFrom:
      secretKeyRef:
        name: {{ include "kramio.secretName" . }}
        key: CELERY_BROKER_URL
  {{- end }}
  {{- if .Values.valkey.enabled }}
  - name: REDIS_URL
    value: redis://{{ include "kramio.component" (list . "valkey") }}:6379/0
  {{- else }}
  - name: REDIS_URL
    valueFrom:
      secretKeyRef:
        name: {{ include "kramio.secretName" . }}
        key: REDIS_URL
        optional: true
  {{- end }}
  {{- with .Values.extraEnv }}
  {{- toYaml . | nindent 2 }}
  {{- end }}
{{- end }}

{{/* Writable /tmp for read-only root file systems. */}}
{{- define "kramio.tmpVolume" -}}
- name: tmp
  emptyDir:
    sizeLimit: 256Mi
{{- end }}

{{/*
Init container of the backend, worker and beat: wait until the migration Job of this
revision has applied every migration (`migrate --check` exits 0).
*/}}
{{- define "kramio.waitForMigrations" -}}
- name: wait-for-migrations
  image: {{ include "kramio.backendImage" . }}
  imagePullPolicy: {{ .Values.backendImage.pullPolicy }}
  command:
    - sh
    - -c
    - |
      until /app/.venv/bin/python manage.py migrate --check >/dev/null 2>&1; do
        echo "Waiting for the database migrations..."
        sleep 5
      done
  {{- include "kramio.backendEnv" . | nindent 2 }}
  securityContext:
    {{- include "kramio.containerSecurityContext" . | nindent 4 }}
    readOnlyRootFilesystem: true
  resources:
    requests: { cpu: 10m, memory: 128Mi }
    limits: { memory: 384Mi }
  volumeMounts:
    - name: tmp
      mountPath: /tmp
{{- end }}

{{/* Checksums that restart the pods when the settings or the chart's Secret change. */}}
{{- define "kramio.configChecksums" -}}
checksum/config: {{ include (print .Template.BasePath "/configmap.yaml") . | sha256sum }}
checksum/secret: {{ include (print .Template.BasePath "/secret.yaml") . | sha256sum }}
{{- end }}

{{/* NetworkPolicy peers: pods of this release with one of the components: (list $ (list "web")). */}}
{{- define "kramio.peers" -}}
{{- $root := index . 0 }}
- podSelector:
    matchExpressions:
      - { key: app.kubernetes.io/instance, operator: In, values: [{{ $root.Release.Name | quote }}] }
      - { key: app.kubernetes.io/component, operator: In, values: [{{ join ", " (index . 1) }}] }
{{- end }}

{{- define "pdg-mcp.fullname" -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "pdg-mcp.labels" -}}
app.kubernetes.io/name: pdg-mcp
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end -}}

{{- define "pdg-mcp.selector" -}}
app.kubernetes.io/name: pdg-mcp
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "pdg-mcp.keycloak.fullname" -}}
{{- printf "%s-keycloak" (include "pdg-mcp.fullname" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "pdg-mcp.postgres.fullname" -}}
{{- printf "%s-keycloak-db" (include "pdg-mcp.fullname" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "pdg-mcp.keycloak.selector" -}}
app.kubernetes.io/name: keycloak
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "pdg-mcp.postgres.selector" -}}
app.kubernetes.io/name: keycloak-db
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{/* the bundled Keycloak's realm with keycloak.enabled, else auth.realmUrl */}}
{{- define "pdg-mcp.realmUrl" -}}
{{- if .Values.keycloak.enabled -}}
{{- printf "https://%s/realms/%s" .Values.keycloak.host .Values.keycloak.realm -}}
{{- else -}}
{{- required "auth.realmUrl is required without keycloak.enabled" .Values.auth.realmUrl -}}
{{- end -}}
{{- end -}}

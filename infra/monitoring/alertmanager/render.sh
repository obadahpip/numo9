#!/usr/bin/env bash
# Render alertmanager.yml from the template (S-04-T10) with the client-provided recipients.
#
#   infra/monitoring/alertmanager/render.sh [ENV_FILE]     (default: the repository's .env)
#
# Only the listed variables are substituted (envsubst allow-list), so Alertmanager's own
# {{ template }} syntax and any other "$" stay untouched. Refuses when a recipient is missing:
# an Alertmanager without recipients would swallow every alert.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
env_file="${1:-}"
if [[ -n "$env_file" ]]; then
  set -a
  # shellcheck disable=SC1090
  . "$env_file"
  set +a
fi

required=(ALERT_SMTP_HOST ALERT_EMAIL_FROM ALERT_SMTP_USER ALERT_EMAIL_CRITICAL ALERT_EMAIL_ONCALL)
missing=()
for name in "${required[@]}"; do
  if [[ -z "${!name:-}" ]]; then
    missing+=("$name")
  fi
done
if ((${#missing[@]})); then
  echo "render.sh: missing ${missing[*]} (client-provided alert recipients, SOPS .env)" >&2
  exit 1
fi

# shellcheck disable=SC2016 # literal names: the envsubst allow-list
allow='${ALERT_SMTP_HOST} ${ALERT_EMAIL_FROM} ${ALERT_SMTP_USER} ${ALERT_EMAIL_CRITICAL} ${ALERT_EMAIL_ONCALL}'
envsubst "$allow" < "$here/alertmanager.yml.tmpl" > "$here/alertmanager.yml.new"
mv "$here/alertmanager.yml.new" "$here/alertmanager.yml"
echo "render.sh: wrote $here/alertmanager.yml"

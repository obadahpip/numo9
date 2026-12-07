#!/usr/bin/env bash
# Alert drill (S-04-T13): trigger each alert class on the production stack, wait until
# Alertmanager has it active, restore, and write a drill report with the times.
#
#   infra/monitoring/drill/alert_drill.sh [--dry-run] [--only CLASS ...]
#
# Classes (in order): test-alert, worker, database, certificate, heartbeat.
#   test-alert   manage.py ops_test_alert --minutes 15          → NUMO9TestAlert (info)
#   worker       docker compose stop worker                     → NUMO9CeleryWorkersDown
#   database     docker compose pause postgres                  → NUMO9PostgresDown
#                (maintenance window only: the app is down while paused)
#   certificate  an already-expired test host in targets/tls.yml → NUMO9CertificateExpiringSoon
#   heartbeat    docker compose stop alertmanager for 6 min     → the heartbeat service's alert
# Alertmanager's API answers "fired"; the operator types the time each recipient received it
# (email / chat / SMS / heartbeat service) — the "received" column of the report.
#
# Environment: APP_COMPOSE (app compose command), MON_COMPOSE (monitoring compose command),
# ALERTMANAGER_URL (default http://127.0.0.1:9093), DRILL_REPORT_DIR, DRILL_TIMEOUT (s, per
# class, default 900), DRILL_POLL (s, default 15), DRILL_NO_PROMPT=1 (leave "received" empty),
# DRILL_EXPIRED_HOST (default expired.badssl.com:443).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
app="${APP_COMPOSE:-docker compose -p numo9}"
mon="${MON_COMPOSE:-docker compose -f $repo/infra/monitoring/docker-compose.monitoring.yml}"
am="${ALERTMANAGER_URL:-http://127.0.0.1:9093}"
timeout_s="${DRILL_TIMEOUT:-900}"
poll="${DRILL_POLL:-15}"
expired_host="${DRILL_EXPIRED_HOST:-expired.badssl.com:443}"
tls_targets="$repo/infra/monitoring/prometheus/targets/tls.yml"
report_dir="${DRILL_REPORT_DIR:-$repo/docs/operations/drills}"
dry_run=0
only=()
while (($#)); do
  case "$1" in
    --dry-run) dry_run=1 ;;
    --only) only+=("$2"); shift ;;
    *) echo "alert_drill: unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done
classes=(test-alert worker database certificate heartbeat)
if ((${#only[@]})); then classes=("${only[@]}"); fi

run() {
  if ((dry_run)); then echo "  would run: $1"; else eval "$1"; fi
}
now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Wait until Alertmanager lists ALERTNAME as active; print the time (or "not fired").
wait_active() {
  local name="$1" deadline=$((SECONDS + timeout_s))
  if ((dry_run)); then echo "dry-run"; return 0; fi
  while ((SECONDS < deadline)); do
    if curl -fsS "$am/api/v2/alerts?active=true&silenced=false&inhibited=false&filter=alertname%3D%22$name%22" \
      | grep -q "\"alertname\":\"$name\""; then
      now
      return 0
    fi
    sleep "$poll"
  done
  echo "not fired"
}

received() {
  local name="$1" answer=""
  if ((dry_run)) || [[ "${DRILL_NO_PROMPT:-0}" == 1 ]]; then echo ""; return 0; fi
  read -r -p "Time $name was received by every recipient (UTC, empty = not received): " answer
  echo "$answer"
}

trigger() {
  case "$1" in
    test-alert) run "$app exec -T backend python manage.py ops_test_alert --minutes 15" ;;
    worker) run "$app stop worker" ;;
    database) run "$app pause postgres" ;;
    certificate)
      run "cp '$tls_targets' '$tls_targets.drill-backup'"
      run "printf -- '- targets: [\"%s\"]\n  labels: { probe: drill }\n' '$expired_host' > '$tls_targets'" ;;
    heartbeat) run "$mon stop alertmanager" ;;
  esac
}

restore() {
  case "$1" in
    test-alert) run "$app exec -T backend python manage.py ops_test_alert --clear" ;;
    worker) run "$app start worker" ;;
    database) run "$app unpause postgres" ;;
    certificate) run "mv '$tls_targets.drill-backup' '$tls_targets'" ;;
    heartbeat) run "$mon start alertmanager" ;;
  esac
}

alert_of() {
  case "$1" in
    test-alert) echo NUMO9TestAlert ;;
    worker) echo NUMO9CeleryWorkersDown ;;
    database) echo NUMO9PostgresDown ;;
    certificate) echo NUMO9CertificateExpiringSoon ;;
    heartbeat) echo HEARTBEAT ;;
    *) echo "alert_drill: unknown class $1" >&2; exit 2 ;;
  esac
}

stamp="$(date -u +%Y-%m-%d)"
report="$report_dir/$stamp-alert-drill.md"
rows=()
for class in "${classes[@]}"; do
  name="$(alert_of "$class")"
  echo "== $class ($name)"
  started="$(now)"
  trigger "$class"
  if [[ "$name" == HEARTBEAT ]]; then
    # Nothing to poll: Alertmanager itself is down. Wait out the heartbeat grace period.
    run "sleep 360"
    fired="(external heartbeat service)"
  else
    fired="$(wait_active "$name")"
  fi
  got="$(received "$name")"
  restore "$class"
  rows+=("| $class | $name | $started | $fired | ${got:-} |")
done

if ((dry_run)); then
  printf '%s\n' "${rows[@]}"
  exit 0
fi
mkdir -p "$report_dir"
{
  echo "# Alert drill — $stamp (S-04-T13)"
  echo
  echo "Operator: ${DRILL_OPERATOR:-?} · Alertmanager: $am · release: ${NUMO9_TAG:-?}"
  echo
  echo "| Class | Alert | Triggered (UTC) | Active in Alertmanager (UTC) | Received by recipients (UTC) |"
  echo "|---|---|---|---|---|"
  printf '%s\n' "${rows[@]}"
  echo
  echo "Every class must show both times; a missing one is a finding to fix and re-drill."
} > "$report"
echo "alert_drill: report written to $report"

#!/usr/bin/env bash
# Tests of alert_drill.sh (S-04-T13) with stubbed docker and curl — no stack needed.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../alert_drill.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

# 1. Dry run: every class planned with trigger and restore, nothing executed.
out="$(bash "$script" --dry-run)"
for expect in "ops_test_alert --minutes 15" "stop worker" "pause postgres" "expired.badssl.com" \
  "stop alertmanager" "ops_test_alert --clear" "start worker" "unpause postgres" "start alertmanager"; do
  grep -q -- "$expect" <<<"$out" || fail "dry run misses: $expect"
done
echo "ok   dry run plans the five classes"

# 2. A run with stubs: the commands are logged, Alertmanager answers "active" at once, the
#    report has a row per class with a fired time.
mkdir -p "$work/bin"
cat > "$work/bin/curl" <<'STUB'
#!/usr/bin/env bash
name="$(printf '%s' "$*" | sed -n 's/.*alertname%3D%22\([A-Za-z0-9]*\)%22.*/\1/p')"
echo "[{\"labels\":{\"alertname\":\"$name\"}}]"
STUB
chmod +x "$work/bin/curl"
tls="$work/tls.yml"
printf '[]\n' > "$tls"
PATH="$work/bin:$PATH" APP_COMPOSE="echo app" MON_COMPOSE="echo mon" DRILL_NO_PROMPT=1 \
  DRILL_POLL=0 DRILL_REPORT_DIR="$work/reports" \
  bash "$script" --only test-alert --only worker --only database >"$work/log"
report="$(ls "$work"/reports/*-alert-drill.md)"
for alert in NUMO9TestAlert NUMO9CeleryWorkersDown NUMO9PostgresDown; do
  grep -Eq "\| $alert \| [0-9TZ:-]+ \| [0-9]{4}-[0-9]{2}-[0-9]{2}T" "$report" || fail "$alert row"
done
grep -q "app stop worker" "$work/log" || fail "worker not stopped"
grep -q "app start worker" "$work/log" || fail "worker not restarted"
echo "ok   stubbed run writes a report row per class with the fired time"

# 3. An alert that never fires is reported as such (and the run still restores).
cat > "$work/bin/curl" <<'STUB'
#!/usr/bin/env bash
echo "[]"
STUB
PATH="$work/bin:$PATH" APP_COMPOSE="echo app" DRILL_NO_PROMPT=1 DRILL_POLL=0 DRILL_TIMEOUT=0 \
  DRILL_REPORT_DIR="$work/reports2" bash "$script" --only worker >"$work/log2"
grep -q "not fired" "$work"/reports2/*-alert-drill.md || fail "not fired missing"
grep -q "app start worker" "$work/log2" || fail "not restored"
echo "ok   an alert that doesn't fire is reported and the class is restored"
echo "all alert drill tests passed"

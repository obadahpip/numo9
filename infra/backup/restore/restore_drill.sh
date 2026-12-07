#!/usr/bin/env bash
# Restore drill (S-05-T07): provision a fresh instance → restore the latest backup and a chosen
# point in time → trial-balance tie-out of every organisation against the go-live baseline →
# timing report. Production is never touched: restores go to the new instance only.
#
#   restore_drill.sh --pitr "2027-02-15 10:30:00+00" --baseline DIR [--as-of DATE] [--keep]
#
#   --pitr      the point in time to restore to (second restore)
#   --baseline  directory with the go-live baseline (T-05-T18): tb.csv in tb.sql's format
#   --as-of     the baseline's date (default: the date in DIR/as_of.txt)
#   --keep      leave the instance running for inspection (default: destroyed at the end)
#
# Steps run through replaceable commands (tests, other hosts): DRILL_PROVISION_CMD (prints the
# Docker host to use, e.g. ssh://root@<ip>), DRILL_RESTORE_CMD (gets RESTORE_TYPE=latest|time
# and RESTORE_TARGET), DRILL_TB_CMD (prints the restored trial balance CSV for AS_OF),
# DRILL_DESTROY_CMD. Defaults: Hetzner Cloud server via hcloud (hel1, the production size) with
# the numo9-postgres image, pgBackRest restore from repo1.
# Prints the timing report and writes it to DRILL_REPORT_DIR (default docs/operations/drills).
# Exit 0 only when both restores tie out and the latest restore took < 60 minutes (RTO).
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
pitr="" baseline="" as_of="" keep=0
while (($#)); do
  case "$1" in
    --pitr) pitr="$2"; shift ;;
    --baseline) baseline="$2"; shift ;;
    --as-of) as_of="$2"; shift ;;
    --keep) keep=1 ;;
    *) echo "restore_drill: unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done
if [[ -z "$pitr" || -z "$baseline" || ! -f "$baseline/tb.csv" ]]; then
  echo "usage: restore_drill.sh --pitr TIMESTAMP --baseline DIR(with tb.csv) [--as-of DATE]" >&2
  exit 2
fi
as_of="${as_of:-$(cat "$baseline/as_of.txt" 2>/dev/null || true)}"
[[ -n "$as_of" ]] || { echo "restore_drill: --as-of or $baseline/as_of.txt needed" >&2; exit 2; }
rto_minutes="${DRILL_RTO_MINUTES:-60}"
report_dir="${DRILL_REPORT_DIR:-$repo/docs/operations/drills}"
server="numo9-restore-drill-$(date -u +%Y%m%d%H%M)"
image="${DRILL_IMAGE:-numo9-postgres:16.15}"

# ---- default steps (Hetzner Cloud + Docker over SSH) ---------------------------------------------
# shellcheck disable=SC2329 # the default_* steps are called indirectly by step()
default_provision() {
  hcloud server create --name "$server" --type "${DRILL_SERVER_TYPE:-cpx32}" --location hel1 \
    --image docker-ce --ssh-key "${DRILL_SSH_KEY:?DRILL_SSH_KEY}" >/dev/null
  local ip
  ip="$(hcloud server ip "$server")"
  for _ in $(seq 1 60); do
    ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 "root@$ip" true 2>/dev/null && break
    sleep 5
  done
  echo "ssh://root@$ip"
}
# shellcheck disable=SC2329
default_restore() {
  local name="restore-$RESTORE_TYPE" target=()
  [[ "$RESTORE_TYPE" == time ]] && target=(--type=time "--target=$RESTORE_TARGET" --target-action=promote)
  [[ "$RESTORE_TYPE" == latest ]] && target=(--type=default --target-action=promote)
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run -d --name "$name" --env-file "${DRILL_ENV_FILE:-/opt/numo9/.env.backup}" \
    -v "$name-data:/var/lib/postgresql/data" --entrypoint bash "$image" -c "
      set -e; chown postgres:postgres /var/lib/postgresql/data
      gosu postgres pgbackrest --stanza=numo9 --repo=1 --archive-mode=off ${target[*]} restore
      exec gosu postgres postgres -c archive_mode=off -c listen_addresses=''" >/dev/null
  for _ in $(seq 1 360); do
    docker exec "$name" psql -U postgres -d numo9 -Atc "select not pg_is_in_recovery()" 2>/dev/null \
      | grep -q t && return 0
    sleep 10
  done
  return 1
}
# shellcheck disable=SC2329
default_tb() {
  docker cp "$here/tb.sql" "restore-$RESTORE_TYPE:/tb.sql" >/dev/null
  docker exec "restore-$RESTORE_TYPE" psql -U postgres -d numo9 -v "as_of='$AS_OF'" -At -F ',' \
    -f /tb.sql
}
# shellcheck disable=SC2329
default_destroy() {
  hcloud server delete "$server" >/dev/null
}
step() {
  local override="$1" fallback="$2"
  if [[ -n "$override" ]]; then
    # shellcheck disable=SC2086
    $override
  else
    "$fallback"
  fi
}

# ---- the drill ------------------------------------------------------------------------------------
t0="$(date +%s)"
work="$(mktemp -d)"
# shellcheck disable=SC2329 # called by the EXIT trap
cleanup() {
  if ((keep == 0)); then step "${DRILL_DESTROY_CMD:-}" default_destroy || true; fi
  rm -rf "$work"
}
trap cleanup EXIT

if ! host="$(step "${DRILL_PROVISION_CMD:-}" default_provision)"; then
  echo "restore_drill: provisioning failed" >&2
  exit 1
fi
export DOCKER_HOST="${host:-${DOCKER_HOST:-}}"
t_provisioned="$(date +%s)"
export AS_OF="$as_of"
rows=() overall=0
declare -A took=()
for kind in latest time; do
  export RESTORE_TYPE="$kind" RESTORE_TARGET="$pitr"
  label="latest"
  [[ "$kind" == time ]] && label="point in time ($pitr)"
  started="$(date +%s)"
  if ! step "${DRILL_RESTORE_CMD:-}" default_restore; then
    rows+=("| $label | restore FAILED | — | — |")
    overall=1
    continue
  fi
  restored="$(date +%s)"
  took[$kind]=$((restored - started))
  if ! step "${DRILL_TB_CMD:-}" default_tb > "$work/tb-$kind.csv"; then
    rows+=("| $label | $((restored - started)) s | TB query FAILED | — |")
    overall=1
    continue
  fi
  orgs="$(cut -d, -f1 "$baseline/tb.csv" | sort -u | wc -l | tr -d ' ')"
  if diff -q <(sort "$baseline/tb.csv") <(sort "$work/tb-$kind.csv") >/dev/null; then
    tie="0.00 — all $orgs organisations match the baseline"
  else
    differing="$(diff <(sort "$baseline/tb.csv") <(sort "$work/tb-$kind.csv") \
      | grep -E '^[<>]' | cut -c3- | cut -d, -f1 | sort -u | wc -l | tr -d ' ')"
    tie="DIFFERENT — $differing of $orgs organisations"
    overall=1
  fi
  rows+=("| $label | $((restored - started)) s | $tie | $(($(date +%s) - restored)) s |")
done
t_end="$(date +%s)"
latest_minutes=$(( (${took[latest]:-999999} + 59) / 60 ))
rto="PASS"
if (( ${took[latest]:-999999} >= rto_minutes * 60 )); then rto="FAIL"; overall=1; fi

report="$(cat <<REPORT
# Restore drill — $(date -u +%Y-%m-%d) (S-05-T07)

Instance: $server ($([[ -n "${host:-}" ]] && echo "$host" || echo local)) · image $image ·
baseline $(basename "$baseline") as of $as_of · operator ${DRILL_OPERATOR:-?}

| Restore | Restore time | Trial-balance tie-out vs baseline | Tie-out time |
|---|---|---|---|
$(printf '%s\n' "${rows[@]}")

- Provisioning: $((t_provisioned - t0)) s
- Latest restore: ${took[latest]:-n/a} s (≈ $latest_minutes min) — RTO < $rto_minutes min: **$rto**
- Total drill: $((t_end - t0)) s
REPORT
)"
echo "$report"
mkdir -p "$report_dir"
echo "$report" > "$report_dir/$(date -u +%Y-%m-%d)-restore-drill.md"
echo "restore_drill: duration $((t_end - t0)) s; report in $report_dir"
if [[ -x "$here/../pgbackrest/report-backup.sh" ]]; then
  "$here/../pgbackrest/report-backup.sh" drill "$overall" "$t0" "$t_end" 0 \
    "latest restore ${took[latest]:-n/a} s, RTO $rto; $(printf '%s ' "${rows[@]}" | tr -s ' ')" \
    || true
fi
exit "$overall"

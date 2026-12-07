#!/usr/bin/env bash
# Nightly backup verification (S-05-T04): prove the latest backup can be restored and is intact.
#
#   1. pgbackrest check            — repository reachable, WAL archiving works (production)
#   2. restore the latest backup   — into a SCRATCH container + volume (archive_mode=off, so it
#                                     never writes into the production repository), replaying WAL
#                                     to the end of the archive
#   3. verify.sql on the copy      — row counts, every posted entry and organisation balances,
#                                     order-independent checksum of posted journal lines
#   4. compare with the last run   — counts never lower (soft delete only); the checksum of the
#                                     lines that existed last time is unchanged (append-only)
#   5. metrics + cleanup           — numo9_backup_verify_success / _last_run_timestamp_seconds /
#                                     _duration_seconds / _rows{table}; scratch always removed
# Alert NUMO9BackupVerificationFailed fires on 0 or no run for 26 h (S-04).
#
#   verify-backup.sh             (timer numo9-backup-verify, daily 05:15 UTC, after the backups)
#
# Each step's command can be replaced (tests, another host): VERIFY_CHECK_CMD,
# VERIFY_RESTORE_CMD, VERIFY_SQL_CMD (prints key|value lines; gets PREV_MAX_ID), VERIFY_CLEANUP_CMD.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
state="${VERIFY_STATE:-/var/lib/numo9/backup-verify.state}"
textfile_dir="${TEXTFILE_DIR:-/var/lib/docker/volumes/numo9-node-textfile/_data}"
# The postgres + pgBackRest image of infra/backup/postgres (built on the server at deployment).
image="${VERIFY_IMAGE:-numo9-postgres:16.15}"
scratch="numo9-verify"
env_file="${VERIFY_ENV_FILE:-/opt/numo9/.env.backup}"

# shellcheck disable=SC2329 # the default_* steps are called indirectly by run_step
default_check() {
  docker compose -p numo9 exec -T --user postgres postgres pgbackrest --stanza=numo9 check
}
# shellcheck disable=SC2329
default_restore() {
  docker rm -f "$scratch" >/dev/null 2>&1 || true
  docker volume rm "$scratch-data" >/dev/null 2>&1 || true
  docker run -d --name "$scratch" --env-file "$env_file" -e POSTGRES_PASSWORD=verify \
    -v "$scratch-data:/var/lib/postgresql/data" -v "$here/verify.sql:/verify.sql:ro" \
    --entrypoint bash "$image" -c '
      set -e
      chown postgres:postgres /var/lib/postgresql/data
      gosu postgres pgbackrest --stanza=numo9 --repo=1 --archive-mode=off \
        --type=default --target-action=promote restore
      exec gosu postgres postgres -c archive_mode=off -c listen_addresses=""' >/dev/null
  for _ in $(seq 1 360); do
    if docker exec "$scratch" pg_isready -U postgres -q 2>/dev/null \
      && docker exec "$scratch" psql -U postgres -d numo9 -Atc "select not pg_is_in_recovery()" \
        2>/dev/null | grep -q t; then
      return 0
    fi
    sleep 10
  done
  echo "verify-backup: the restored copy did not come up within an hour" >&2
  return 1
}
# shellcheck disable=SC2329
default_sql() {
  docker exec "$scratch" psql -U postgres -d numo9 -v "prev_max_id=$PREV_MAX_ID" -At -F '|' \
    -f /verify.sql
}
# shellcheck disable=SC2329
default_cleanup() {
  docker rm -f "$scratch" >/dev/null 2>&1 || true
  docker volume rm "$scratch-data" >/dev/null 2>&1 || true
}
run_step() {
  local override="$1" fallback="$2"
  if [[ -n "$override" ]]; then
    # shellcheck disable=SC2086
    $override
  else
    "$fallback"
  fi
}

started="$(date +%s)"
failure=""
declare -A prev=()
if [[ -f "$state" ]]; then
  while IFS='|' read -r key value; do [[ -n "$key" ]] && prev["$key"]="$value"; done < "$state"
fi
export PREV_MAX_ID="${prev[max_line_id]:-0}"
trap 'run_step "${VERIFY_CLEANUP_CMD:-}" default_cleanup' EXIT

declare -A got=()
if ! run_step "${VERIFY_CHECK_CMD:-}" default_check; then
  failure="pgbackrest check failed"
elif ! run_step "${VERIFY_RESTORE_CMD:-}" default_restore; then
  failure="restore of the latest backup failed"
else
  if ! output="$(run_step "${VERIFY_SQL_CMD:-}" default_sql)"; then
    failure="verification queries failed"
  else
    while IFS='|' read -r key value; do [[ -n "$key" ]] && got["$key"]="$value"; done <<<"$output"
    if [[ "${got[unbalanced_entries]:-x}" != 0 ]]; then
      failure="${got[unbalanced_entries]:-?} posted entries don't balance"
    elif [[ "${got[unbalanced_orgs]:-x}" != 0 ]]; then
      failure="${got[unbalanced_orgs]:-?} organisation books don't balance"
    elif [[ -n "${prev[checksum.all]:-}" && "${got[checksum.upto_prev]:-}" != "${prev[checksum.all]}" ]]; then
      failure="posted journal lines changed since the last verification (checksum)"
    else
      for key in "${!prev[@]}"; do
        if [[ "$key" == rows.* ]] && (( ${got[$key]:-0} < ${prev[$key]} )); then
          failure="$key fell from ${prev[$key]} to ${got[$key]:-0}"
        fi
      done
    fi
  fi
fi
finished="$(date +%s)"
success=1
[[ -n "$failure" ]] && success=0

mkdir -p "$textfile_dir"
tmp="$(mktemp "$textfile_dir/.numo9_backup_verify.XXXXXX")"
{
  echo "# HELP numo9_backup_verify_success 1 when the last backup verification passed."
  echo "# TYPE numo9_backup_verify_success gauge"
  echo "numo9_backup_verify_success $success"
  echo "# TYPE numo9_backup_verify_last_run_timestamp_seconds gauge"
  echo "numo9_backup_verify_last_run_timestamp_seconds $finished"
  echo "# TYPE numo9_backup_verify_duration_seconds gauge"
  echo "numo9_backup_verify_duration_seconds $((finished - started))"
  echo "# TYPE numo9_backup_verify_rows gauge"
  for key in "${!got[@]}"; do
    [[ "$key" == rows.* ]] && echo "numo9_backup_verify_rows{table=\"${key#rows.}\"} ${got[$key]}"
  done
} > "$tmp"
chmod 0644 "$tmp"
mv "$tmp" "$textfile_dir/numo9_backup_verify.prom"

if ((success)); then
  mkdir -p "$(dirname "$state")"
  for key in "${!got[@]}"; do echo "$key|${got[$key]}"; done | sort > "$state.new"
  mv "$state.new" "$state"
fi
if [[ -x "$here/../pgbackrest/report-backup.sh" ]]; then
  "$here/../pgbackrest/report-backup.sh" verify "$((1 - success))" "$started" "$finished" 0 \
    "$failure" || true
fi
if ((success)); then
  echo "verify-backup: OK in $((finished - started))s (max line ${got[max_line_id]:-0})"
  exit 0
fi
echo "verify-backup: FAILED — $failure" >&2
exit 1

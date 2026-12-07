#!/usr/bin/env bash
# One scheduled pgBackRest backup (S-05-T02): full or diff, to repo1 (hel1) then repo2 (fsn1).
#
#   run-backup.sh full|diff
#
# On success writes, for Prometheus (node_exporter textfile collector):
#   numo9_backup_last_success_timestamp_seconds{kind="full|diff"}
#   numo9_backup_last_duration_seconds{kind}
#   numo9_backup_last_size_bytes{kind}            (repository size of the new backup, repo1)
# and always numo9_backup_last_run_timestamp_seconds{kind} and numo9_backup_last_result{kind}
# (1 ok, 0 failed). NUMO9BackupTooOld fires when no full/diff succeeded for 26 h. The outcome is
# also reported to Numo9 for the console (S-05-T09) when report-backup.sh is present.
set -uo pipefail

kind="${1:-}"
if [[ "$kind" != full && "$kind" != diff ]]; then
  echo "usage: run-backup.sh full|diff" >&2
  exit 2
fi
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pgbr="${PGBACKREST_CMD:-docker compose -p numo9 exec -T --user postgres postgres pgbackrest}"
textfile_dir="${TEXTFILE_DIR:-/var/lib/docker/volumes/numo9-node-textfile/_data}"
stanza="${PGBACKREST_STANZA:-numo9}"

started="$(date +%s)"
status=0
for repo in 1 2; do
  # shellcheck disable=SC2086 # the command is a word list by design
  if ! $pgbr --stanza="$stanza" --repo="$repo" --type="$kind" backup; then
    status=1
    echo "run-backup: $kind backup to repo$repo failed" >&2
  fi
done
finished="$(date +%s)"

size=0
if ((status == 0)); then
  # shellcheck disable=SC2086
  info="$($pgbr --stanza="$stanza" --repo=1 --output=json info 2>/dev/null || true)"
  size="$(printf '%s' "$info" | python3 -c '
import json, sys
try:
    backups = json.load(sys.stdin)[0]["backup"]
    print(backups[-1]["info"]["repository"]["delta"])
except Exception:
    print(0)
')"
fi

mkdir -p "$textfile_dir"
prom="$textfile_dir/numo9_backup_$kind.prom"
previous_success=""
if [[ -f "$prom" ]]; then
  previous_success="$(grep '^numo9_backup_last_success_timestamp_seconds' "$prom" | awk '{print $2}')"
fi
tmp="$(mktemp "$textfile_dir/.numo9_backup.XXXXXX")"
{
  echo "# HELP numo9_backup_last_run_timestamp_seconds When the last scheduled backup ended."
  echo "# TYPE numo9_backup_last_run_timestamp_seconds gauge"
  echo "numo9_backup_last_run_timestamp_seconds{kind=\"$kind\"} $finished"
  echo "# HELP numo9_backup_last_result 1 when the last scheduled backup succeeded on both repositories."
  echo "# TYPE numo9_backup_last_result gauge"
  echo "numo9_backup_last_result{kind=\"$kind\"} $((1 - status))"
  if ((status == 0)); then
    echo "# HELP numo9_backup_last_success_timestamp_seconds When the last successful backup ended."
    echo "# TYPE numo9_backup_last_success_timestamp_seconds gauge"
    echo "numo9_backup_last_success_timestamp_seconds{kind=\"$kind\"} $finished"
    echo "# HELP numo9_backup_last_duration_seconds Duration of the last successful backup."
    echo "# TYPE numo9_backup_last_duration_seconds gauge"
    echo "numo9_backup_last_duration_seconds{kind=\"$kind\"} $((finished - started))"
    echo "# HELP numo9_backup_last_size_bytes Repository size of the last successful backup."
    echo "# TYPE numo9_backup_last_size_bytes gauge"
    echo "numo9_backup_last_size_bytes{kind=\"$kind\"} ${size:-0}"
  elif [[ -n "$previous_success" ]]; then
    # A failure keeps the previous success time, so the age alert keeps counting from it.
    echo "# TYPE numo9_backup_last_success_timestamp_seconds gauge"
    echo "numo9_backup_last_success_timestamp_seconds{kind=\"$kind\"} $previous_success"
  fi
} > "$tmp"
chmod 0644 "$tmp"
mv "$tmp" "$prom"

if [[ -x "$here/report-backup.sh" ]]; then
  "$here/report-backup.sh" "$kind" "$status" "$started" "$finished" "${size:-0}" || true
fi
echo "run-backup: $kind status=$status duration=$((finished - started))s"
exit "$status"

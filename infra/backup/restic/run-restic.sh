#!/usr/bin/env bash
# Documents backup (S-05-T03): the `files` bucket (hel1) → restic repository in a SEPARATE
# bucket under a separate Object Storage account (fsn1), encrypted (AES-256, restic password),
# daily. restic can't read a bucket directly, so the bucket is first mirrored incrementally to a
# local directory with rclone (read-only credentials), then snapshotted.
#
#   run-restic.sh            # daily (numo9-backup-documents.timer)
#
# Environment (SOPS .env): RCLONE_CONFIG_SRC_* (source bucket, read-only key),
# RESTIC_REPOSITORY=s3:https://fsn1.your-objectstorage.com/numo9-documents-backup,
# RESTIC_PASSWORD, AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY (the backup account's key).
# Retention (backup policy §4): 35 daily, 13 monthly, 7 yearly snapshots; prune on Sundays.
# Metrics: numo9_backup_last_success_timestamp_seconds{kind="documents"} and friends.
set -uo pipefail

rclone="${RCLONE_CMD:-rclone}"
restic="${RESTIC_CMD:-restic}"
mirror="${DOCUMENTS_MIRROR:-/var/lib/numo9/files-mirror}"
source_remote="${DOCUMENTS_SOURCE:-src:numo9-files}"
textfile_dir="${TEXTFILE_DIR:-/var/lib/docker/volumes/numo9-node-textfile/_data}"
weekday="${WEEKDAY:-$(date -u +%u)}"

started="$(date +%s)"
status=0
step() {
  # shellcheck disable=SC2086 # commands are word lists by design
  if ! "$@"; then
    echo "run-restic: failed: $*" >&2
    status=1
  fi
}

mkdir -p "$mirror"
# shellcheck disable=SC2086
step $rclone sync --fast-list --checksum "$source_remote" "$mirror"
if ((status == 0)); then
  # shellcheck disable=SC2086
  step $restic backup --tag documents --host numo9-prod "$mirror"
fi
if ((status == 0)); then
  # shellcheck disable=SC2086
  step $restic forget --tag documents --keep-daily 35 --keep-monthly 13 --keep-yearly 7
  if [[ "$weekday" == 7 ]]; then
    # shellcheck disable=SC2086
    step $restic prune
    # shellcheck disable=SC2086
    step $restic check --read-data-subset=5%
  fi
fi
finished="$(date +%s)"

mkdir -p "$textfile_dir"
prom="$textfile_dir/numo9_backup_documents.prom"
previous=""
if [[ -f "$prom" ]]; then
  previous="$(awk '/^numo9_backup_last_success_timestamp_seconds/ {print $2}' "$prom")"
fi
tmp="$(mktemp "$textfile_dir/.numo9_backup_documents.XXXXXX")"
{
  echo "# TYPE numo9_backup_last_run_timestamp_seconds gauge"
  echo "numo9_backup_last_run_timestamp_seconds{kind=\"documents\"} $finished"
  echo "# TYPE numo9_backup_last_result gauge"
  echo "numo9_backup_last_result{kind=\"documents\"} $((1 - status))"
  success="$previous"
  if ((status == 0)); then success="$finished"; fi
  if [[ -n "$success" ]]; then
    echo "# TYPE numo9_backup_last_success_timestamp_seconds gauge"
    echo "numo9_backup_last_success_timestamp_seconds{kind=\"documents\"} $success"
  fi
  if ((status == 0)); then
    echo "# TYPE numo9_backup_last_duration_seconds gauge"
    echo "numo9_backup_last_duration_seconds{kind=\"documents\"} $((finished - started))"
  fi
} > "$tmp"
chmod 0644 "$tmp"
mv "$tmp" "$prom"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -x "$here/../pgbackrest/report-backup.sh" ]]; then
  "$here/../pgbackrest/report-backup.sh" documents "$status" "$started" "$finished" 0 || true
fi
echo "run-restic: status=$status duration=$((finished - started))s"
exit "$status"

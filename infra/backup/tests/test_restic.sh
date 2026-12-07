#!/usr/bin/env bash
# Tests of the documents backup (S-05-T03) with stubbed rclone / restic / aws.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
backup="$here/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
for tool in rclone restic aws; do
  cat > "$work/$tool" <<STUB
#!/usr/bin/env bash
echo "$tool \$*" >> "$work/calls"
[[ "\${STUB_FAIL:-}" == "$tool" ]] && exit 1
if [[ "$tool" == restic && "\$1" == restore ]]; then
  target="\$(printf '%s\n' "\$@" | awk 'prev=="--target"{print} {prev=\$0}')"
  include="\$(printf '%s\n' "\$@" | awk 'prev=="--include"{print} {prev=\$0}')"
  mkdir -p "\$(dirname "\$target\$include")" && echo receipt > "\$target\$include"
fi
exit 0
STUB
  chmod +x "$work/$tool"
done
export RCLONE_CMD="$work/rclone" RESTIC_CMD="$work/restic" AWS_CMD="$work/aws"
export TEXTFILE_DIR="$work/textfile" DOCUMENTS_MIRROR="$work/mirror"

# 1. A weekday: mirror, snapshot, forget with the policy's keep rules; no prune; metrics.
WEEKDAY=3 bash "$backup/restic/run-restic.sh" >/dev/null || fail "weekday run failed"
grep -q "rclone sync --fast-list --checksum src:numo9-files $work/mirror" "$work/calls" || fail "sync"
grep -q "restic backup --tag documents" "$work/calls" || fail "backup"
grep -q "restic forget --tag documents --keep-daily 35 --keep-monthly 13 --keep-yearly 7" \
  "$work/calls" || fail "forget policy"
if grep -q "restic prune" "$work/calls"; then fail "pruned on a weekday"; fi
grep -q '^numo9_backup_last_result{kind="documents"} 1$' "$work/textfile/numo9_backup_documents.prom" \
  || fail "result metric"
echo "ok   weekday: sync → snapshot → forget (35 d / 13 m / 7 y), metrics"

# 2. Sunday: prune and a 5 % data check.
: > "$work/calls"
WEEKDAY=7 bash "$backup/restic/run-restic.sh" >/dev/null || fail "sunday run failed"
grep -q "restic prune" "$work/calls" || fail "sunday prune"
grep -q "restic check --read-data-subset=5%" "$work/calls" || fail "sunday check"
echo "ok   sunday: prune + check"

# 3. Mirror failure: no snapshot, result 0, last success kept.
: > "$work/calls"
if STUB_FAIL=rclone WEEKDAY=3 bash "$backup/restic/run-restic.sh" >/dev/null 2>&1; then
  fail "failed sync exited zero"
fi
if grep -q "restic backup" "$work/calls"; then fail "snapshot after a failed sync"; fi
grep -q '^numo9_backup_last_result{kind="documents"} 0$' "$work/textfile/numo9_backup_documents.prom" \
  || fail "failure metric"
grep -q '^numo9_backup_last_success_timestamp_seconds{kind="documents"}' \
  "$work/textfile/numo9_backup_documents.prom" || fail "previous success not kept"
echo "ok   sync failure: no snapshot, result 0, previous success kept"

# 4. File restore into a scratch directory.
out="$(bash "$backup/restic/restore-file.sh" org/abc/2026/11/receipt.pdf latest "$work/restore")"
grep -q "restored to $work/restore$work/mirror/org/abc/2026/11/receipt.pdf" <<<"$out" || fail "restore"
echo "ok   one file restored from the latest snapshot into a scratch directory"

# 5. Bucket versioning + lifecycle applied and read back.
: > "$work/calls"
bash "$backup/buckets/apply-bucket-policies.sh" files >/dev/null
grep -q "put-bucket-versioning --bucket numo9-files --versioning-configuration Status=Enabled" \
  "$work/calls" || fail "versioning"
grep -q "put-bucket-lifecycle-configuration --bucket numo9-files" "$work/calls" || fail "lifecycle"
grep -q "get-bucket-lifecycle-configuration --bucket numo9-files" "$work/calls" || fail "read back"
echo "ok   versioning + lifecycle applied and read back"
echo "all restic tests passed"

#!/usr/bin/env bash
# Tests of run-backup.sh (S-05-T02) with a stubbed pgbackrest — no database needed.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../pgbackrest/run-backup.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

cat > "$work/pgbackrest" <<'STUB'
#!/usr/bin/env bash
echo "$*" >> "$STUB_LOG"
if [[ "$*" == *" info"* ]]; then
  echo '[{"backup":[{"info":{"repository":{"delta":1048576}}}]}]'
  exit 0
fi
[[ "${STUB_FAIL_REPO:-}" != "" && "$*" == *"--repo=$STUB_FAIL_REPO "* ]] && exit 1
exit 0
STUB
chmod +x "$work/pgbackrest"
export STUB_LOG="$work/calls" PGBACKREST_CMD="$work/pgbackrest" TEXTFILE_DIR="$work/textfile"

# 1. full: both repositories, metrics with success time, duration and size.
bash "$script" full >/dev/null || fail "full backup exited non-zero"
grep -q -- "--stanza=numo9 --repo=1 --type=full backup" "$work/calls" || fail "repo1 not backed up"
grep -q -- "--stanza=numo9 --repo=2 --type=full backup" "$work/calls" || fail "repo2 not backed up"
prom="$work/textfile/numo9_backup_full.prom"
grep -q '^numo9_backup_last_result{kind="full"} 1$' "$prom" || fail "result not 1"
grep -q '^numo9_backup_last_size_bytes{kind="full"} 1048576$' "$prom" || fail "size"
success="$(awk '/^numo9_backup_last_success_timestamp_seconds/ {print $2}' "$prom")"
[[ -n "$success" ]] || fail "no success time"
echo "ok   full → both repos, success time, size"

# 2. diff failing on repo2: exit 1, result 0, no new success time but the previous one kept.
sleep 1
bash "$script" diff >/dev/null || fail "first diff failed"
first="$(awk '/^numo9_backup_last_success_timestamp_seconds/ {print $2}' "$work/textfile/numo9_backup_diff.prom")"
sleep 1
if STUB_FAIL_REPO=2 bash "$script" diff >/dev/null 2>&1; then fail "a failed repo2 exited zero"; fi
diff_prom="$work/textfile/numo9_backup_diff.prom"
grep -q '^numo9_backup_last_result{kind="diff"} 0$' "$diff_prom" || fail "result not 0"
kept="$(awk '/^numo9_backup_last_success_timestamp_seconds/ {print $2}' "$diff_prom")"
[[ "$kept" == "$first" ]] || fail "previous success time not kept ($kept vs $first)"
echo "ok   diff failing on repo2 → result 0, last success kept (age alert keeps counting)"

# 3. A bad argument is refused.
if bash "$script" incremental >/dev/null 2>&1; then fail "incr accepted"; fi
echo "ok   only full|diff accepted"
echo "all run-backup tests passed"

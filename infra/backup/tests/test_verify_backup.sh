#!/usr/bin/env bash
# Tests of verify-backup.sh (S-05-T04) with stubbed steps — no database or Docker needed.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../verify/verify-backup.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
export VERIFY_STATE="$work/state" TEXTFILE_DIR="$work/textfile"
export VERIFY_CHECK_CMD=true VERIFY_RESTORE_CMD=true VERIFY_CLEANUP_CMD="touch $work/cleaned"
prom="$work/textfile/numo9_backup_verify.prom"

# shellcheck disable=SC2016 # $PREV_MAX_ID expands in the stub, not here
sql() {  # write a stub printing the given verify.sql output
  printf '#!/usr/bin/env bash\necho "PREV=$PREV_MAX_ID" >> %s/prev\ncat <<OUT\n%s\nOUT\n' "$work" "$1" \
    > "$work/sql.sh"
  chmod +x "$work/sql.sh"
  export VERIFY_SQL_CMD="$work/sql.sh"
}
GOOD="rows.ledger_journalline|200
rows.audit_event|50
unbalanced_entries|0
unbalanced_orgs|0
max_line_id|200
checksum.upto_prev|0
checksum.all|987654"

# 1. First run: passes, state written, metrics 1 with row counts, scratch cleaned.
sql "$GOOD"
bash "$script" >/dev/null || fail "first run failed"
grep -q '^numo9_backup_verify_success 1$' "$prom" || fail "success metric"
grep -q '^numo9_backup_verify_rows{table="ledger_journalline"} 200$' "$prom" || fail "rows metric"
grep -q '^checksum.all|987654$' "$work/state" || fail "state"
[[ -f "$work/cleaned" ]] || fail "scratch not cleaned"
echo "ok   first run passes, records state and metrics, cleans up"

# 2. Next night: new lines, old range unchanged → passes; PREV_MAX_ID passed to the queries.
sql "rows.ledger_journalline|260
rows.audit_event|55
unbalanced_entries|0
unbalanced_orgs|0
max_line_id|260
checksum.upto_prev|987654
checksum.all|123456"
bash "$script" >/dev/null || fail "second run failed"
grep -q "PREV=200" "$work/prev" || fail "prev max id not passed"
echo "ok   growth with an unchanged old range passes"

# 3. Old lines changed → fails, state kept.
sql "rows.ledger_journalline|270
rows.audit_event|56
unbalanced_entries|0
unbalanced_orgs|0
max_line_id|270
checksum.upto_prev|111
checksum.all|222"
if bash "$script" >/dev/null 2>"$work/err"; then fail "changed lines passed"; fi
grep -q "checksum" "$work/err" || fail "reason"
grep -q '^numo9_backup_verify_success 0$' "$prom" || fail "failure metric"
grep -q '^checksum.all|123456$' "$work/state" || fail "state overwritten after a failure"
echo "ok   changed posted lines fail; state kept"

# 4. Fewer rows than last time → fails (soft delete only).
sql "rows.ledger_journalline|100
rows.audit_event|55
unbalanced_entries|0
unbalanced_orgs|0
max_line_id|260
checksum.upto_prev|123456
checksum.all|123456"
if bash "$script" >/dev/null 2>"$work/err"; then fail "lost rows passed"; fi
grep -q "rows.ledger_journalline fell from 260 to 100" "$work/err" || fail "rows reason"
echo "ok   a table that shrank fails"

# 5. Unbalanced books → fails.
sql "${GOOD//unbalanced_entries|0/unbalanced_entries|2}"
rm -f "$work/state"
if bash "$script" >/dev/null 2>"$work/err"; then fail "unbalanced passed"; fi
grep -q "2 posted entries don't balance" "$work/err" || fail "balance reason"
echo "ok   unbalanced entries fail"

# 6. Restore failure → fails, still cleaned up.
rm -f "$work/cleaned"
if VERIFY_RESTORE_CMD=false bash "$script" >/dev/null 2>"$work/err"; then fail "restore failure passed"; fi
grep -q "restore of the latest backup failed" "$work/err" || fail "restore reason"
[[ -f "$work/cleaned" ]] || fail "not cleaned after a failure"
echo "ok   restore failure fails and still cleans the scratch copy"
echo "all verify-backup tests passed"

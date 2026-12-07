#!/usr/bin/env bash
# Tests of restore_drill.sh (S-05-T07) with stubbed provisioning / restore / TB steps.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../restore/restore_drill.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
mkdir -p "$work/baseline"
cat > "$work/baseline/tb.csv" <<'CSV'
11111111-1111-1111-1111-111111111111,accounting,1000,1500.00
11111111-1111-1111-1111-111111111111,accounting,4000,-1500.00
22222222-2222-2222-2222-222222222222,accounting,1000,200.00
22222222-2222-2222-2222-222222222222,accounting,4000,-200.00
CSV
echo 2027-01-31 > "$work/baseline/as_of.txt"
cat > "$work/tb.sh" <<STUB
#!/usr/bin/env bash
echo "\$RESTORE_TYPE \$AS_OF" >> "$work/tb-calls"
if [[ "\${TB_DIFF:-}" == "\$RESTORE_TYPE" ]]; then
  sed 's/200.00/201.00/; s/-200.00/-201.00/' "$work/baseline/tb.csv"
else
  tac "$work/baseline/tb.csv"   # same lines, another order
fi
STUB
chmod +x "$work/tb.sh"
export DRILL_PROVISION_CMD="echo ssh://root@203.0.113.10" DRILL_RESTORE_CMD=true
export DRILL_TB_CMD="$work/tb.sh" DRILL_DESTROY_CMD="touch $work/destroyed"
export DRILL_REPORT_DIR="$work/reports"

# 1. Both restores tie out: exit 0, report with durations and the RTO verdict, instance destroyed.
out="$(bash "$script" --pitr "2027-02-15 10:30:00+00" --baseline "$work/baseline")"
grep -q "| latest | [0-9]* s | 0.00 — all 2 organisations match the baseline |" <<<"$out" || fail "latest row"
grep -q "| point in time (2027-02-15 10:30:00+00) | [0-9]* s | 0.00 — all 2 organisations" <<<"$out" \
  || fail "pitr row"
grep -q "RTO < 60 min: \*\*PASS\*\*" <<<"$out" || fail "RTO"
grep -q "restore_drill: duration [0-9]* s" <<<"$out" || fail "duration line"
grep -q "latest 2027-01-31" "$work/tb-calls" || fail "as_of not passed (latest)"
grep -q "time 2027-01-31" "$work/tb-calls" || fail "as_of not passed (time)"
[[ -f "$work/destroyed" ]] || fail "instance not destroyed"
ls "$work"/reports/*-restore-drill.md >/dev/null || fail "report file"
echo "ok   both restores tie out at 0.00; RTO PASS; duration printed; instance destroyed"

# 2. A difference in one organisation fails the drill and names how many differ.
rm -f "$work/destroyed"
export TB_DIFF=time
if out="$(bash "$script" --pitr "2027-02-15 10:30:00+00" --baseline "$work/baseline")"; then
  fail "difference passed"
fi
unset TB_DIFF
grep -q "DIFFERENT — 1 of 2 organisations" <<<"$out" || fail "difference row"
[[ -f "$work/destroyed" ]] || fail "not destroyed after a failure"
echo "ok   a trial-balance difference fails the drill"

# 3. A failed restore fails; --keep leaves the instance.
rm -f "$work/destroyed"
if DRILL_RESTORE_CMD=false bash "$script" --pitr x --baseline "$work/baseline" --keep >/dev/null; then
  fail "restore failure passed"
fi
[[ ! -f "$work/destroyed" ]] || fail "--keep destroyed the instance"
echo "ok   restore failure fails; --keep keeps the instance"

# 4. Over the RTO fails.
if DRILL_RTO_MINUTES=0 bash "$script" --pitr x --baseline "$work/baseline" >"$work/out4"; then
  fail "RTO breach passed"
fi
grep -q "RTO < 0 min: \*\*FAIL\*\*" "$work/out4" || fail "RTO fail line"
echo "ok   a restore slower than the RTO fails"

# 5. Arguments are required.
if bash "$script" --baseline "$work/baseline" >/dev/null 2>&1; then fail "no --pitr accepted"; fi
echo "ok   --pitr and --baseline required"
echo "all restore drill tests passed"

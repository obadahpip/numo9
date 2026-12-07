#!/usr/bin/env bash
# Tests of run-golden-path.sh (S-04-T11) with a stubbed journey command.
#   bash infra/monitoring/synthetic/tests/test_run_golden_path.sh
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../run-golden-path.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

# 1. A passing journey → success 1, a duration and a timestamp.
TEXTFILE_DIR="$work" SYNTHETIC_CMD="true" bash "$script" >/dev/null || fail "pass run exited non-zero"
prom="$work/numo9_synthetic.prom"
grep -q '^numo9_synthetic_success{check="golden-path"} 1$' "$prom" || fail "success not 1"
grep -Eq '^numo9_synthetic_duration_seconds\{check="golden-path"\} [0-9]+\.[0-9]{3}$' "$prom" \
  || fail "duration missing"
ts="$(awk '/^numo9_synthetic_last_run_timestamp_seconds/ {print $2}' "$prom")"
now="$(date +%s)"
(( now - ts < 10 )) || fail "timestamp not recent ($ts vs $now)"
echo "ok   pass → success 1"

# 2. A failing journey → success 0, exit status passed through, file replaced atomically.
if TEXTFILE_DIR="$work" SYNTHETIC_CMD="false" bash "$script" >/dev/null; then
  fail "fail run exited zero"
fi
grep -q '^numo9_synthetic_success{check="golden-path"} 0$' "$prom" || fail "success not 0"
[[ -z "$(find "$work" -name '.numo9_synthetic.*')" ]] || fail "temporary file left behind"
echo "ok   fail → success 0, exit status kept"

# 3. A hanging journey is cut by the timeout and counts as a failure.
if TEXTFILE_DIR="$work" SYNTHETIC_TIMEOUT=1 SYNTHETIC_CMD="sleep 5" bash "$script" >/dev/null; then
  fail "timeout run exited zero"
fi
grep -q '^numo9_synthetic_success{check="golden-path"} 0$' "$prom" || fail "timeout not a failure"
echo "ok   hang → timeout → success 0"
echo "all synthetic runner tests passed"

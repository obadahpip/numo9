#!/usr/bin/env bash
# Tests of report-backup.sh (S-05-T09) with a stubbed curl.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../pgbackrest/report-backup.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
cat > "$work/curl" <<STUB
#!/usr/bin/env bash
printf '%s\n' "\$@" > "$work/args"
[[ "\${CURL_FAIL:-}" == 1 ]] && exit 7
exit 0
STUB
chmod +x "$work/curl"
export CURL_CMD="$work/curl"

# 1. Reported with the token, JSON body with the outcome.
NUMO9_BACKUP_REPORT_TOKEN=t0ken bash "$script" full 0 1773100000 1773101800 123 'repo1 "and" repo2'
grep -qx "Authorization: Bearer t0ken" "$work/args" || fail "token header"
body="$(grep '^{' "$work/args")"
python3 -c '
import json, sys
body = json.loads(sys.argv[1])
assert body == {"kind": "full", "succeeded": True, "started_at": 1773100000,
                "finished_at": 1773101800, "size_bytes": 123,
                "detail": "repo1 \"and\" repo2"}, body
' "$body" || fail "body"
grep -qx "http://127.0.0.1:8000/webhooks/backup-report" "$work/args" || fail "url"
echo "ok   reports the run as JSON with the bearer token"

# 2. A failed job is reported as not succeeded.
NUMO9_BACKUP_REPORT_TOKEN=t0ken bash "$script" verify 1 1 2 0
grep -q '"succeeded": false' "$work/args" || fail "failure flag"
echo "ok   a non-zero status is reported as failed"

# 3. Never fails the caller: no token, or the app unreachable.
rm -f "$work/args"
bash "$script" diff 0 1 2 0 2>/dev/null || fail "no token failed the caller"
[[ ! -f "$work/args" ]] || fail "posted without a token"
CURL_FAIL=1 NUMO9_BACKUP_REPORT_TOKEN=t0ken bash "$script" diff 0 1 2 0 2>/dev/null \
  || fail "unreachable app failed the caller"
echo "ok   no token / unreachable app never fail the backup job"
echo "all report-backup tests passed"

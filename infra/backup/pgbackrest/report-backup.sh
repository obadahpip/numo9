#!/usr/bin/env bash
# Report one backup-job run to Numo9 (S-05-T09) for the console's "Backups & restores" page.
#
#   report-backup.sh KIND STATUS STARTED FINISHED SIZE [DETAIL]
#     KIND      full | diff | documents | verify | archive | drill
#     STATUS    the job's exit status (0 = succeeded)
#     STARTED / FINISHED   epoch seconds;  SIZE  bytes (0 when not applicable)
#
# POSTs JSON to NUMO9_REPORT_URL (default http://127.0.0.1:8000/webhooks/backup-report) with
# "Authorization: Bearer $NUMO9_BACKUP_REPORT_TOKEN". Never fails the job that calls it: a
# missing token or an unreachable app only prints a warning (the Prometheus metrics and alerts
# don't depend on this report).
set -uo pipefail
kind="${1:?kind}"; status="${2:?status}"; started="${3:?started}"; finished="${4:?finished}"
size="${5:-0}"; detail="${6:-}"
url="${NUMO9_REPORT_URL:-http://127.0.0.1:8000/webhooks/backup-report}"
token="${NUMO9_BACKUP_REPORT_TOKEN:-}"
curl_cmd="${CURL_CMD:-curl}"
if [[ -z "$token" ]]; then
  echo "report-backup: NUMO9_BACKUP_REPORT_TOKEN not set — run not reported" >&2
  exit 0
fi
body="$(python3 -c '
import json, sys
kind, status, started, finished, size, detail = sys.argv[1:7]
print(json.dumps({"kind": kind, "succeeded": status == "0", "started_at": int(started),
                  "finished_at": int(finished), "size_bytes": int(size or 0),
                  "detail": detail[:500]}))
' "$kind" "$status" "$started" "$finished" "$size" "$detail")"
# shellcheck disable=SC2086 # the command may carry options
if ! $curl_cmd -fsS -m 10 -X POST -H "Authorization: Bearer $token" \
  -H "Content-Type: application/json" --data "$body" "$url" >/dev/null; then
  echo "report-backup: could not report the $kind run to $url" >&2
fi
exit 0

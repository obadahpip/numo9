#!/usr/bin/env bash
# Monthly and yearly archive copies of a full backup (S-05-T05, backup policy §4).
#
#   archive-backup.sh monthly [YYYY-MM]   # first full backup of the month → monthly/YYYY-MM/
#   archive-backup.sh yearly  [YYYY]      # first full backup of the year  → yearly/YYYY/
#                                         #   with object lock COMPLIANCE for 7 years
#   archive-backup.sh verify  PREFIX      # show the retention of one archived object
#
# The copy is server-side inside the hel1 `numo9-backups` bucket: the backup set directory
# (pgbackrest/backup/numo9/<label>/, self-contained thanks to archive-copy=y) plus backup.info and
# archive.info, still encrypted with the repository cipher (escrowed key, S-05-T06). Monthly
# copies expire by lifecycle after 400 days; yearly copies are locked 7 years (≥ CRA six years)
# and then expire by lifecycle. Timers: monthly on the 8th, yearly on 8 January (a weekly full
# exists by then).
set -euo pipefail

mode="${1:-}"
aws="${AWS_CMD:-aws}"
pgbr="${PGBACKREST_CMD:-docker compose -p numo9 exec -T --user postgres postgres pgbackrest}"
bucket="${ARCHIVE_BUCKET:-numo9-backups}"
endpoint="${ARCHIVE_ENDPOINT:-https://hel1.your-objectstorage.com}"
retain_years="${ARCHIVE_RETAIN_YEARS:-7}"
today="${TODAY:-$(date -u +%Y-%m-%d)}"

s3() {
  # shellcheck disable=SC2086
  $aws --endpoint-url "$endpoint" "$@"
}

case "$mode" in
  monthly) period="${2:-${today:0:7}}"; prefix="monthly/$period" ;;
  yearly) period="${2:-${today:0:4}}"; prefix="yearly/$period" ;;
  verify)
    target="${2:?archive prefix, e.g. yearly/2027}"
    key="$(s3 s3api list-objects-v2 --bucket "$bucket" --prefix "$target/" --max-items 1 \
      --query 'Contents[0].Key' --output text)"
    s3 s3api get-object-retention --bucket "$bucket" --key "$key"
    exit 0 ;;
  *) echo "usage: archive-backup.sh monthly [YYYY-MM] | yearly [YYYY] | verify PREFIX" >&2; exit 2 ;;
esac

# The first full backup whose label falls in the period (labels: YYYYMMDD-HHMMSSF).
# shellcheck disable=SC2086
info="$($pgbr --stanza=numo9 --repo=1 --output=json info)"
compact="${period//-/}"
label="$(printf '%s' "$info" | python3 -c '
import json, sys
period = sys.argv[1]
backups = json.load(sys.stdin)[0]["backup"]
fulls = sorted(b["label"] for b in backups if b["type"] == "full" and b["label"].startswith(period))
print(fulls[0] if fulls else "")
' "$compact")"
if [[ -z "$label" ]]; then
  echo "archive-backup: no full backup in $period" >&2
  exit 1
fi

source="s3://$bucket/pgbackrest/backup/numo9"
lock=()
if [[ "$mode" == yearly ]]; then
  until="$(python3 -c '
import datetime as dt, sys
today = dt.date.fromisoformat(sys.argv[1]); years = int(sys.argv[2])
try:
    until = today.replace(year=today.year + years)
except ValueError:  # 29 February
    until = today.replace(year=today.year + years, day=28)
print(f"{until.isoformat()}T00:00:00Z")
' "$today" "$retain_years")"
  lock=(--object-lock-mode COMPLIANCE --object-lock-retain-until-date "$until")
fi
s3 s3 cp --recursive "$source/$label/" "s3://$bucket/$prefix/$label/" "${lock[@]}"
for file in backup.info archive.info; do
  repo_file="s3://$bucket/pgbackrest/backup/numo9/$file"
  [[ "$file" == archive.info ]] && repo_file="s3://$bucket/pgbackrest/archive/numo9/$file"
  s3 s3 cp "$repo_file" "s3://$bucket/$prefix/$file" "${lock[@]}"
done
echo "archive-backup: $mode $period ← $label → s3://$bucket/$prefix/${until:+ (locked until $until)}"

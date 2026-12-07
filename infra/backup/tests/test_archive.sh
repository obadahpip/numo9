#!/usr/bin/env bash
# Tests of archive-backup.sh (S-05-T05) with stubbed pgbackrest and aws.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../archive/archive-backup.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
cat > "$work/pgbackrest" <<'STUB'
#!/usr/bin/env bash
cat <<'JSON'
[{"backup":[
 {"label":"20261227-021500F","type":"full"},
 {"label":"20270103-021500F","type":"full"},
 {"label":"20270103-021500F_20270104-021500D","type":"diff"},
 {"label":"20270110-021500F","type":"full"},
 {"label":"20270207-021500F","type":"full"}]}]
JSON
STUB
cat > "$work/aws" <<STUB
#!/usr/bin/env bash
echo "aws \$*" >> "$work/calls"
if [[ "\$*" == *"list-objects-v2"* ]]; then echo "yearly/2027/20270103-021500F/backup.manifest"; fi
if [[ "\$*" == *"get-object-retention"* ]]; then
  echo '{"Retention":{"Mode":"COMPLIANCE","RetainUntilDate":"2034-01-08T00:00:00Z"}}'
fi
exit 0
STUB
chmod +x "$work/pgbackrest" "$work/aws"
export PGBACKREST_CMD="$work/pgbackrest" AWS_CMD="$work/aws"

# 1. Yearly: the first full of 2027, copied with a 7-year COMPLIANCE lock.
TODAY=2027-01-08 bash "$script" yearly >"$work/out"
grep -q "s3 cp --recursive s3://numo9-backups/pgbackrest/backup/numo9/20270103-021500F/ s3://numo9-backups/yearly/2027/20270103-021500F/ --object-lock-mode COMPLIANCE --object-lock-retain-until-date 2034-01-08T00:00:00Z" \
  "$work/calls" || fail "yearly copy with lock"
grep -q "pgbackrest/archive/numo9/archive.info s3://numo9-backups/yearly/2027/archive.info --object-lock-mode COMPLIANCE" \
  "$work/calls" || fail "archive.info locked"
grep -q "locked until 2034-01-08" "$work/out" || fail "output"
echo "ok   yearly: first full of the year, COMPLIANCE lock 7 years"

# 2. Monthly: first full of February, no lock (lifecycle expires it after 400 days).
: > "$work/calls"
TODAY=2027-02-08 bash "$script" monthly >/dev/null
grep -q "backup/numo9/20270207-021500F/ s3://numo9-backups/monthly/2027-02/20270207-021500F/$" \
  "$work/calls" || fail "monthly copy"
if grep -q "object-lock" "$work/calls"; then fail "monthly copy locked"; fi
echo "ok   monthly: first full of the month, no lock"

# 3. No full in the period → error, nothing copied.
: > "$work/calls"
if TODAY=2027-03-08 bash "$script" monthly >/dev/null 2>&1; then fail "empty month passed"; fi
[[ ! -s "$work/calls" ]] || fail "copied something"
echo "ok   no full backup in the period → error"

# 4. 29 February + 7 years → 28 February.
: > "$work/calls"
cat > "$work/pgbackrest" <<'STUB'
#!/usr/bin/env bash
echo '[{"backup":[{"label":"20280227-021500F","type":"full"}]}]'
STUB
TODAY=2028-02-29 bash "$script" yearly 2028 >/dev/null
grep -q "retain-until-date 2035-02-28T00:00:00Z" "$work/calls" || fail "leap day"
echo "ok   leap day retention date"

# 5. Verify shows the lock of an archived object ("test object locked").
out="$(bash "$script" verify yearly/2027)"
grep -q '"Mode":"COMPLIANCE"' <<<"$out" || fail "verify"
echo "ok   verify prints the object's retention"
echo "all archive tests passed"

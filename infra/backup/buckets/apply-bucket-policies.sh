#!/usr/bin/env bash
# Versioning + lifecycle of the buckets (S-05-T03), idempotent; run once per bucket
# with that bucket's account credentials (AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY):
#
#   apply-bucket-policies.sh files             # hel1 `numo9-files`: versions kept 30 days
#   apply-bucket-policies.sh documents-backup  # fsn1 restic bucket (separate account)
#
# Prints the policy read back from the bucket ("lifecycle policy visible").
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
aws="${AWS_CMD:-aws}"
case "${1:-}" in
  files) bucket=numo9-files; endpoint=https://hel1.your-objectstorage.com ;;
  documents-backup) bucket=numo9-documents-backup; endpoint=https://fsn1.your-objectstorage.com ;;
  *) echo "usage: apply-bucket-policies.sh files|documents-backup" >&2; exit 2 ;;
esac
policy="$here/$1-lifecycle.json"
s3api() {
  # shellcheck disable=SC2086
  $aws s3api --endpoint-url "$endpoint" "$@"
}
s3api put-bucket-versioning --bucket "$bucket" --versioning-configuration Status=Enabled
s3api put-bucket-lifecycle-configuration --bucket "$bucket" --lifecycle-configuration "file://$policy"
s3api get-bucket-versioning --bucket "$bucket"
s3api get-bucket-lifecycle-configuration --bucket "$bucket"

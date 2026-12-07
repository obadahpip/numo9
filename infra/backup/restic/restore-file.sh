#!/usr/bin/env bash
# Restore documents from the restic repository (S-05-T03): one file, a folder, or everything,
# from the latest snapshot or a given one, into a scratch directory — never straight into the
# live bucket. Upload back with rclone only after checking the files.
#
#   restore-file.sh <path inside the bucket> [snapshot id|latest] [target dir]
#   e.g. restore-file.sh org/7f3c…/2026/11/receipt-123.pdf latest /tmp/restore
set -euo pipefail
path="${1:?path inside the bucket, e.g. org/<id>/2026/11/file.pdf}"
snapshot="${2:-latest}"
target="${3:-/tmp/numo9-restore}"
restic="${RESTIC_CMD:-restic}"
mirror="${DOCUMENTS_MIRROR:-/var/lib/numo9/files-mirror}"
mkdir -p "$target"
# shellcheck disable=SC2086
$restic restore "$snapshot" --tag documents --target "$target" --include "$mirror/$path"
restored="$target$mirror/$path"
if [[ ! -e "$restored" ]]; then
  echo "restore-file: $path is not in snapshot $snapshot" >&2
  exit 1
fi
echo "restore-file: restored to $restored"
sha256sum "$restored" 2>/dev/null || true

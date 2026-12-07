#!/usr/bin/env bash
# Backup key escrow (S-05-T06): an age-encrypted copy of the backup keys for the Client, and the
# drill that proves the escrow copy decrypts and holds the keys in use.
#
#   escrow.sh create ENV_FILE RECIPIENTS_FILE OUT_DIR
#       ENV_FILE         the SOPS-decrypted backup environment (never committed)
#       RECIPIENTS_FILE  age public keys: the Client's escrow key + GMA's break-glass key
#       → OUT_DIR/numo9-backup-escrow-<date>.age  and  …-fingerprints.txt (safe to file)
#   escrow.sh verify ESCROW_FILE IDENTITY_FILE ENV_FILE
#       decrypts with the escrow identity and checks every key matches the ones in use (by
#       SHA-256 fingerprint); prints fingerprints only, never a key.
#
# Keys escrowed: PGBACKREST_REPO1_CIPHER_PASS, PGBACKREST_REPO2_CIPHER_PASS, RESTIC_PASSWORD (the
# keys without which an encrypted backup is unreadable). Object Storage access keys are not
# escrowed: they are re-issued from the Hetzner console.
set -euo pipefail
umask 077
KEYS=(PGBACKREST_REPO1_CIPHER_PASS PGBACKREST_REPO2_CIPHER_PASS RESTIC_PASSWORD)
age_cmd="${AGE_CMD:-age}"

value_of() {  # value of NAME in an env file (KEY=VALUE lines), without sourcing it
  local name="$1" file="$2"
  grep -E "^${name}=" "$file" | tail -n 1 | cut -d= -f2-
}
fingerprint() { printf '%s' "$1" | sha256sum | cut -c1-16; }

case "${1:-}" in
  create)
    env_file="${2:?ENV_FILE}"; recipients="${3:?RECIPIENTS_FILE}"; out="${4:?OUT_DIR}"
    stamp="$(date -u +%Y%m%d)"
    mkdir -p "$out"
    plain="$(mktemp)"
    trap 'rm -f "$plain"' EXIT
    {
      echo "# Numo9 backup key escrow — $stamp. Keep sealed; see docs/operations/backup-keys.md."
      for name in "${KEYS[@]}"; do
        value="$(value_of "$name" "$env_file")"
        if [[ -z "$value" ]]; then
          echo "escrow: $name is empty in $env_file" >&2
          exit 1
        fi
        echo "$name=$value"
      done
    } > "$plain"
    $age_cmd -R "$recipients" -o "$out/numo9-backup-escrow-$stamp.age" "$plain"
    {
      echo "# Fingerprints (first 16 hex of SHA-256) of the escrowed keys — $stamp"
      for name in "${KEYS[@]}"; do
        echo "$name $(fingerprint "$(value_of "$name" "$env_file")")"
      done
      echo "recipients: $(grep -c '^age1' "$recipients")"
    } > "$out/numo9-backup-escrow-$stamp-fingerprints.txt"
    echo "escrow: wrote $out/numo9-backup-escrow-$stamp.age"
    ;;
  verify)
    escrow="${2:?ESCROW_FILE}"; identity="${3:?IDENTITY_FILE}"; env_file="${4:?ENV_FILE}"
    plain="$(mktemp)"
    trap 'rm -f "$plain"' EXIT
    if ! $age_cmd -d -i "$identity" -o "$plain" "$escrow"; then
      echo "escrow: FAILED — the escrow identity can't decrypt $escrow" >&2
      exit 1
    fi
    status=0
    for name in "${KEYS[@]}"; do
      escrowed="$(value_of "$name" "$plain")"
      current="$(value_of "$name" "$env_file")"
      if [[ -n "$escrowed" && "$escrowed" == "$current" ]]; then
        echo "ok       $name $(fingerprint "$escrowed")"
      else
        echo "MISMATCH $name escrow=$(fingerprint "${escrowed:-}") in-use=$(fingerprint "${current:-}")"
        status=1
      fi
    done
    if ((status)); then
      echo "escrow: FAILED — make a new escrow copy (escrow.sh create) and hand it over" >&2
    else
      echo "escrow: OK — the escrow copy decrypts and matches the keys in use"
    fi
    exit "$status"
    ;;
  *)
    echo "usage: escrow.sh create ENV_FILE RECIPIENTS_FILE OUT_DIR | verify ESCROW IDENTITY ENV_FILE" >&2
    exit 2
    ;;
esac

#!/usr/bin/env bash
# Tests of escrow.sh (S-05-T06) with real age keys generated for the test.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$here/../keys/escrow.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
if ! command -v age >/dev/null || ! command -v age-keygen >/dev/null; then
  echo "skip: age not installed"
  exit 0
fi

age-keygen -o "$work/client.key" 2>/dev/null
age-keygen -o "$work/gma.key" 2>/dev/null
age-keygen -o "$work/stranger.key" 2>/dev/null
{ age-keygen -y "$work/client.key"; age-keygen -y "$work/gma.key"; } > "$work/recipients.txt"
secret1="repo1-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')"
cat > "$work/env" <<ENV
PGBACKREST_REPO1_CIPHER_PASS=$secret1
PGBACKREST_REPO2_CIPHER_PASS=repo2-test-pass
RESTIC_PASSWORD=restic-test-pass
OTHER=ignored
ENV

# 1. Create: an age file + fingerprints; no key in plain text anywhere in the output dir.
bash "$script" create "$work/env" "$work/recipients.txt" "$work/out" >/dev/null
escrow="$(ls "$work"/out/*.age)"
if grep -rq -e "$secret1" -e "restic-test-pass" "$work/out"; then fail "a key in plain text"; fi
grep -q "^PGBACKREST_REPO1_CIPHER_PASS [0-9a-f]\{16\}$" "$work"/out/*-fingerprints.txt || fail "fp"
grep -q "^recipients: 2$" "$work"/out/*-fingerprints.txt || fail "recipients"
echo "ok   create: encrypted escrow + fingerprints, nothing in plain text"

# 2. Test decrypt with the Client's escrow key → keys match the ones in use.
out="$(bash "$script" verify "$escrow" "$work/client.key" "$work/env")"
grep -q "escrow: OK" <<<"$out" || fail "client key verify"
if grep -q -e "$secret1" -e "restic-test-pass" <<<"$out"; then fail "verify printed a key"; fi
bash "$script" verify "$escrow" "$work/gma.key" "$work/env" >/dev/null || fail "gma key"
echo "ok   test decrypt with the escrow key (Client's and GMA's) matches the keys in use"

# 3. A key not among the recipients can't decrypt.
if bash "$script" verify "$escrow" "$work/stranger.key" "$work/env" >/dev/null 2>&1; then
  fail "stranger decrypted"
fi
echo "ok   another key can't decrypt"

# 4. After a rotation the old escrow no longer matches → the drill fails.
sed -i 's/^RESTIC_PASSWORD=.*/RESTIC_PASSWORD=rotated-pass/' "$work/env"
if out="$(bash "$script" verify "$escrow" "$work/client.key" "$work/env" 2>&1)"; then
  fail "stale escrow passed"
fi
grep -q "MISMATCH RESTIC_PASSWORD" <<<"$out" || fail "mismatch line"
echo "ok   a rotated key without a new escrow copy fails the drill"

# 5. A missing key refuses to create an escrow.
sed -i '/^PGBACKREST_REPO2_CIPHER_PASS=/d' "$work/env"
if bash "$script" create "$work/env" "$work/recipients.txt" "$work/out2" >/dev/null 2>&1; then
  fail "created without a key"
fi
echo "ok   a missing key refuses the escrow"
echo "all escrow tests passed"

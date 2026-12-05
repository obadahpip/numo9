# PII key rotation (SIN and bank details)

M-01-T18 / T19. Rotating the key-encryption key that protects workers' SINs and direct-deposit
details (`people_worker.sin`, `bank_institution`, `bank_transit`, `bank_account` — S-03
`EncryptedField`s). Do it yearly, when someone with access to the key ring leaves, or at once if
the key may have leaked. Background: [Employee data and privacy](../security/employee-data-privacy.md),
[Secrets and rotation runbook](../security/secrets-runbook.md).

1. **New key** — `python manage.py generate_field_key` prints a base64 AES-256 key. Add it to
   `NUMO9_FIELD_ENCRYPTION_KEYS` under a new id (e.g. `"2027-01"`) **next to** the old one, and set
   `NUMO9_FIELD_ENCRYPTION_ACTIVE_KEY=2027-01` (SOPS: `infra/secrets`). Deploy. New values now use
   the new key; old values still open with the old one.
2. **Rotate** — with the maintenance database role (`BYPASSRLS`; the people tables have forced
   row-level security):
   `python manage.py rotate_pii_key --dry-run` (count), then `python manage.py rotate_pii_key`.
   Each value's data key is re-wrapped under the new key, in batches. Use `--reencrypt` to give
   every value a new data key as well (when a data key itself may be exposed).
3. **Check** — `python manage.py rotate_pii_key --check` exits 1 if any value is still on another
   key.
4. **Retire** — `python manage.py rotate_pii_key --retire 2026-11` fails while a value uses the
   old key, otherwise decrypts every value with a ring **without** it. Then remove the old key from
   `NUMO9_FIELD_ENCRYPTION_KEYS` and deploy. Keep the removed key in the offline escrow until the
   oldest backup made before step 2 has expired (backups still hold values on the old key).
5. The platform-wide `rotate_field_encryption` does the same for every app's encrypted fields;
   run it too when the ring change was not only for people data.

The commands never print plain values. If a step fails half-way, run it again: rows already on
the active key are skipped.

# Employee data and privacy (M-01)

M-01-T19 · Deliverable M-01 (worker master). How Numo9 protects the personal information of an
organisation's employees and contractors — above all the **Social Insurance Number (SIN)** and
direct-deposit **bank details** — under PIPEDA (and Québec's Law 25 for Québec employers), the
CRA's record-keeping rules and the S-03 security baseline. Tables:
[data dictionary — People](../reference/data-dictionary.md#people).

## What is collected and why

| Information | Why (purpose) | Who sees it |
|---|---|---|
| Legal name, date of birth, address, province of employment | Payroll deductions by province, T4 / T4A / RL-1 slips, Record of Employment | People with `hr.worker.view` (HR, Payroll, owner, admin, assigned payroll specialist) |
| SIN (and expiry of a temporary SIN) | Required by the CRA on slips and the ROE; collected only for payroll | Masked (`*** *** 286`) for everyone; full value only by reveal (below) |
| Bank institution, transit and account | Direct deposit of net pay | Masked (`•••• 4521`); full value only by reveal |
| Email, phone, language | Self-service invitation, stubs and letters in the employee's language | `hr.worker.view` |

Numo9 processes this information **for the organisation** (the employer is accountable under
PIPEDA); Numo9 never uses it for anything else. Employees access their own records through
self-service (M-06).

## Protection

- **Encryption at rest** — the SIN and the three bank numbers are `EncryptedField`s (S-03):
  AES-256-GCM with a random data key per value, wrapped by the key ring held outside the database
  (`NUMO9_FIELD_ENCRYPTION_KEYS`, SOPS-encrypted environment — Hetzner has no KMS, ADR-0002). The
  database, its backups and replicas only hold ciphertext; a ciphertext copied to another column
  doesn't decrypt. Bank details submitted for verification (`people_directdepositsubmission`,
  M-04-T07) use the same fields and are rotated by `rotate_pii_key` too; they reach the worker
  only when someone other than the submitter verifies them against the attached void cheque.
- **One door to the values** — code reads them only through `numo9.people.pii` (a test scans the
  app); serializers return masks; no response but the reveal endpoints contains a SIN or bank
  number (tested on every route).
- **Masking on screen** — `*** *** 286` (the last three digits are kept in clear to show the mask
  without decrypting) and `•••• 4521`; copying is blocked while masked.
- **Reveal = permission + fresh password + audit** — `payroll.sin.view` / `payroll.bank.view`
  (Payroll role and payroll specialist; **not** the HR role), a password or authenticator
  confirmation in the last 5 minutes, then the value shows for 60 seconds. Every reveal writes
  `security.value.revealed` with the user, time and IP address — never the value.
- **Audit without values** — changes to these fields appear as "SIN — changed"; a SIN or bank
  number typed into a free-text field is scrubbed from the diff (`[REDACTED]`).
- **Never in logs, errors or search** — every log record and Sentry event is scrubbed by field
  name and by shape (SIN with valid check digit, bank numbers in transit-institution-account and
  institution-transit-account order); semgrep rules in CI refuse code that logs or raises with
  these values; global search indexes names and employee numbers, never the SIN.
- **Never exported** — list exports (CSV / XLSX) have no SIN or bank column; the import report
  shows a changed SIN as "masked". The SIN leaves Numo9 only on the statutory outputs that require
  it (T4 / T4A / RL-1 XML, ROE data — Phase 3 N-08 / N-09) and the EFT file for bank details
  (N-06).
- **Isolation** — organisation-scoped managers and forced row-level security; another
  organisation's worker is a 404 on every route (tenant sweep).
- **Key rotation** — [PII key rotation runbook](../operations/pii-key-rotation.md)
  (`manage.py rotate_pii_key`).

## Retention

- Payroll and employee records are kept **six years** after the end of the tax year they relate
  to (Income Tax Act s. 230 — CRA record-keeping), longer while a CRA review or appeal is open.
- Workers are therefore **never deleted** from the application: "archive" is a soft delete
  (`deleted_at`), the record keeps its history and stays linked to posted pay runs and slips.
- Purging after the retention period is an operations task per organisation (with the
  organisation's written instruction), recorded in the audit log; backups age out on the S-02
  schedule.

## Requests and incidents

- An employee's access or correction request goes to their employer (the organisation); Numo9
  support assists the organisation (audited impersonation, U-06).
- A suspected disclosure of SINs or bank details follows the incident runbook
  ([operations runbook](../operations/runbook.md); security incidents in the
  [security baseline](security-baseline.md)) — the employer decides on notification to the OPC /
  CAI and the employees ("real risk of significant harm").

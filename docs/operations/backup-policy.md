# Backup and retention policy (S-05-T01)

What Numo9 backs up, how often, where, for how long, how it is encrypted and who holds the keys.
The configuration that implements it is in `infra/backup/` (S-05-T02 … T07); the procedures are
in the backup and restore runbook (`docs/operations/backup-runbook.md`, S-05-T14).

> **Status:** proposed by GMA, to be approved by the project lead and the Client (S-05-T01
> acceptance "Approved"). The production server and buckets are bought at deployment
> (ADR-0002); until then this policy is the specification the configuration follows.

## 1. Objectives

| Objective | Target | How it is met |
|---|---|---|
| **RPO** (data lost at most) | **≤ 5 minutes** | continuous WAL archiving with `archive_timeout = 60s`; alert `NUMO9WalArchiveStale` when no segment is archived for 5 minutes |
| **RTO** (back in service within) | **< 1 hour** | scripted restore to a new instance (`restore_drill.sh`), proven by a timed drill on production-sized data (S-05-T08) |
| Integrity | every backup restorable | nightly verification job restores the latest backup and checks it (S-05-T04); alert `NUMO9BackupVerificationFailed` |

## 2. What is backed up

| Data | Tool | Schedule | Notes |
|---|---|---|---|
| PostgreSQL (all organisations' books, audit log, users) | pgBackRest | **full weekly** (Sunday 02:15), **differential daily** (Mon–Sat 02:15), **WAL continuous** | point-in-time recovery to any second inside the retention window |
| Documents bucket (`files`: receipts, attachments, generated PDFs) | restic | **daily** (03:15) snapshot | to a separate bucket under a separate Object Storage account/project; source bucket keeps versions 30 days |
| Go-live baseline (T-05-T18) | checksummed files | once, at go-live | full-ledger export + DB snapshot + SHA-256, kept with the yearly archives |
| Configuration, code | Git (GitHub) + SOPS-encrypted environment files | on every change | not personal data |

Not backed up: Redis (cache, queues — rebuilt), Loki logs (90-day operational logs, S-04),
Prometheus metrics (30 days), container images (rebuilt from tags).

## 3. Where (ADR-0002)

- **Primary repository:** Hetzner Object Storage **`hel1`** (Helsinki), bucket `numo9-backups`,
  object lock (compliance mode) on the yearly archive prefix.
- **Off-site copy:** Hetzner Object Storage **`fsn1`** (Falkenstein), a second pgBackRest
  repository (`repo2`) and the restic repository for documents, under a **separate account /
  project with its own keys**, so one compromised credential can't delete both copies.
- The card says "Canadian object storage"; ADR-0002 (decision-maker, 2026-11-08) moved all
  storage to the EU (Finland + Germany). Backups follow ADR-0002 and are listed in the
  data-residency register (S-02-T09).

## 4. Retention tiers

| Tier | Kept | Implementation |
|---|---|---|
| Daily (differential + WAL for PITR) | **35 days** | pgBackRest `repo1-retention-diff`, WAL expires with its backups |
| Weekly full | **5 weeks** (covers the 35-day daily window) | `repo1-retention-full=5` |
| Monthly | **13 months** | the first full backup of each month is copied to `monthly/` with lifecycle expiry 400 days |
| Yearly | **7 years** (≥ CRA six-year retention, Income Tax Act s. 230(4)) | the first full backup of each calendar year is archived to `yearly/` under **object lock (compliance, 7 years)** — cannot be deleted early by anyone (organisations' fiscal years differ; a yearly copy kept 7 years covers six years after any fiscal year end); documents keep 7 yearly restic snapshots |
| Documents (restic) | 35 daily, 13 monthly, 7 yearly snapshots | `restic forget --keep-daily 35 --keep-monthly 13 --keep-yearly 7` |

Soft-delete only inside the application (records are never removed, S-03 / A-01 rule); the
backups therefore always contain every record that existed.

## 5. Encryption

- **In the backup:** pgBackRest `aes-256-cbc` repository encryption (cipher pass per repository);
  restic AES-256 (repository password). Backups are encrypted **before** they leave the server.
- **In transit:** HTTPS to Object Storage.
- **At rest at the provider:** Hetzner Object Storage server-side encryption, plus the client-side
  encryption above (the provider never holds a key).

## 6. Key custody

| Key | Held in | Who can read it | Escrow |
|---|---|---|---|
| pgBackRest cipher passes (`repo1`, `repo2`) | SOPS + age encrypted environment file (`infra/secrets/prod.sops.env`), decrypted only on the server at deploy | GMA operators with the production age key; the server | sealed escrow copy held by the **Client** (S-05-T06 procedure) |
| restic repository password | same | same | same |
| Object Storage access keys (backup accounts) | same | same | not escrowed — re-issued from the Hetzner console |

Rules: no key in plain text in the repository, chat or email; rotation at least yearly and when a
person with access leaves (S-05-T06); a restore drill uses the escrow copy once a year to prove it
works.

## 7. Restores

- **Never over production without authorisation:** a restore goes to a **new** instance, is
  checked (trial-balance tie-out against the baseline), then traffic is switched — the platform
  owner authorises the switch.
- **Point in time:** any second in the last 35 days; mid-import restores are documented in the
  runbook (restore to just before the import started, then re-run it).
- **Drills:** a timed full restore drill before go-live and **twice a year** after; the nightly
  verification restores the latest backup every day.

## 8. Monitoring

Alerts (S-04): `NUMO9BackupTooOld` (no full/diff for 26 h), `NUMO9WalArchiveStale` (RPO),
`NUMO9BackupVerificationFailed`; the console page **Operations › Backups & restores** (S-05-T09)
shows last backup, PITR window, next run, last drill and retention.

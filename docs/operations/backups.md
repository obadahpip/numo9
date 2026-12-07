# Backup system (S-05)

How the [backup and retention policy](backup-policy.md) is implemented. Everything is in
`infra/backup/`, validated in CI (`monitoring + backups` job); the production server and buckets
are bought at deployment (ADR-0002).

## Database — pgBackRest (S-05-T02)

- **Image:** `infra/backup/postgres/Dockerfile` — `postgres:16.15-bookworm` + pgBackRest (PGDG),
  with `pgbackrest.conf` and `backup.conf`.
- **Repositories:** `repo1` Hetzner Object Storage `hel1` (`numo9-backups`), `repo2` `fsn1`
  (`numo9-backups-offsite`, separate account) — both `aes-256-cbc`, 5 weekly fulls + 35
  differentials (35 days of point-in-time recovery), zstd, block-incremental bundles.
- **WAL:** `archive_mode=on`, `archive_command = pgbackrest … archive-push`, `archive_timeout=60`
  (RPO ≤ 5 minutes), asynchronous push with a 4 GiB local queue.
- **Secrets:** `PGBACKREST_REPO{1,2}_S3_KEY`, `…_S3_KEY_SECRET`, `…_CIPHER_PASS` from the SOPS
  `.env` into the postgres container's environment — never in a file in the repository.
- **Schedule:** `numo9-backup-full.timer` (Sunday 02:15 UTC) and `numo9-backup-diff.timer`
  (Monday–Saturday 02:15) run `infra/backup/pgbackrest/run-backup.sh full|diff`, which backs up to
  repo1 then repo2 and writes `numo9_backup_last_success_timestamp_seconds{kind}`,
  `…_last_duration_seconds`, `…_last_size_bytes`, `…_last_result` to node_exporter's textfile
  directory (alert `NUMO9BackupTooOld`; a failure keeps the previous success time so the age
  keeps counting).

**First run at deployment:** build the image, start Postgres with `backup.conf` included, then
`pgbackrest --stanza=numo9 stanza-create`, `pgbackrest --stanza=numo9 check` (WAL archiving
green), `run-backup.sh full` (first full backup), and confirm `pgbackrest info` lists it in both
repositories (S-05-T02 acceptance).

## Documents — restic (S-05-T03)

- **What:** the `numo9-files` bucket (hel1): receipts, attachments, generated PDFs.
- **How:** `infra/backup/restic/run-restic.sh` (timer `numo9-backup-documents`, daily 03:15 UTC):
  rclone mirrors the bucket incrementally (read-only key) to `/var/lib/numo9/files-mirror`, then
  `restic backup` into `s3:https://fsn1.your-objectstorage.com/numo9-documents-backup` — a
  **separate bucket under a separate account**, AES-256 encrypted with `RESTIC_PASSWORD`;
  `restic forget --keep-daily 35 --keep-monthly 13 --keep-yearly 7`; on Sundays `prune` and
  `check --read-data-subset=5%`. Metrics `numo9_backup_*{kind="documents"}`.
- **Versioning + lifecycle:** `infra/backup/buckets/apply-bucket-policies.sh files` (source:
  versioning on, old versions kept 30 days) and `… documents-backup` (restic bucket: versioning
  on, old versions 7 days); the script prints the policy read back from the bucket.
- **Restore a file:** `infra/backup/restic/restore-file.sh <path in bucket> [snapshot|latest]
  [target dir]` restores into a scratch directory (never into the live bucket) and prints its
  SHA-256; upload it back with rclone after checking it.

At deployment (S-05-T03 acceptance): run the backup once, `restic snapshots` lists it, restore one
known file and compare its checksum with the original.

## Nightly verification (S-05-T04)

`infra/backup/verify/verify-backup.sh` (timer `numo9-backup-verify`, daily 05:15 UTC):

1. `pgbackrest --stanza=numo9 check` on production (repository reachable, WAL archiving works);
2. restore the latest backup from `repo1` into a **scratch** container and volume
   (`numo9-verify`, image built from `infra/backup/postgres`), `--archive-mode=off` so the copy
   never writes into the production repository, WAL replayed to the end of the archive;
3. `infra/backup/verify/verify.sql` on the copy: row counts of key tables, posted entries and
   each organisation's books balance, an order-independent checksum of posted journal lines;
4. compare with the previous successful run (`/var/lib/numo9/backup-verify.state`): no table
   shrank (soft delete only) and the checksum of the lines that existed last time is unchanged
   (posted lines are append-only);
5. publish `numo9_backup_verify_success`, `…_last_run_timestamp_seconds`, `…_duration_seconds`,
   `numo9_backup_verify_rows{table}` (alert `NUMO9BackupVerificationFailed`), report to the
   console, remove the scratch copy (always).

## Retention lifecycle and yearly archives (S-05-T05)

- **Bucket rules** (`infra/backup/buckets/backups-lifecycle.json`, applied with
  `apply-bucket-policies.sh backups`, which also prints the object-lock configuration):
  `pgbackrest/` old versions 7 days (pgBackRest expires its own backups: 5 fulls / 35 days),
  `monthly/` expires after 400 days (13 months), `yearly/` expires after 2,588 days (7 years +
  margin) — after its lock has ended.
- **Archive job** (`infra/backup/archive/archive-backup.sh`, timers on the 8th of each month and
  on 8 January): server-side copy of the first full backup of the month / year (self-contained:
  `archive-copy=y`) plus `backup.info` / `archive.info` into `monthly/YYYY-MM/` or
  `yearly/YYYY/`; yearly copies carry **object lock COMPLIANCE for 7 years** (nobody, including
  the account owner, can delete or shorten it). Still encrypted with the repository cipher —
  the escrowed key (S-05-T06) is needed to restore one.
- **Check a lock:** `archive-backup.sh verify yearly/2027` prints the retention mode and date of
  an archived object (S-05-T05 acceptance "test object locked").
- The `numo9-backups` bucket must be **created with object lock enabled** (it can't be switched
  on later) — part of T-05-T03 provisioning.

## Restore drill script (S-05-T07)

`infra/backup/restore/restore_drill.sh --pitr "<timestamp>" --baseline <dir> [--as-of DATE] [--keep]`

1. **Provision** a fresh Hetzner Cloud server in `hel1` (production size, `docker-ce` image,
   via `hcloud`); Docker commands then run there over SSH (`DOCKER_HOST=ssh://root@<ip>`).
2. **Restore the latest backup** from `repo1` into a container (`--archive-mode=off`, promoted
   at the end of the WAL) and time it.
3. **Restore to the chosen point in time** (`--type=time --target=<timestamp>`) and time it.
4. **Tie-out:** `infra/backup/restore/tb.sql` (trial balance per organisation, book and account,
   as of the baseline date, CSV) on each restored copy is compared line by line with the go-live
   baseline `tb.csv` (T-05-T18 exports the same format) — `0.00 — all N organisations match`, or
   how many differ.
5. **Timing report** printed and written to `docs/operations/drills/<date>-restore-drill.md`:
   provisioning, each restore, each tie-out, total, and **RTO < 60 min PASS/FAIL** on the latest
   restore. The server is destroyed at the end (`--keep` to inspect it). Exit 0 only when both
   restores tie out within the RTO.

Production is never touched. Restoring to a moment in the middle of an import: choose the
timestamp just before the import job started (its start time is in the job dashboard), then run
the import again on the restored copy.

## Console — Operations › Backups & restores (S-05-T09)

`/console/operations/backups` (permission `platform.ops.view`), backed by
`GET /api/v1/platform/ops/backups` (`backend/numo9/ops/backups.py`):

- **Traffic light** with its reasons — red: the last database backup, documents backup or
  verification failed, or none succeeded for 48 h, or nothing was ever recorded; amber: one is
  older than 26 h, or the last restore drill failed, is missing or is older than 6 months;
  green otherwise.
- **Tiles:** last backup (full or differential), point-in-time recovery window (oldest full kept
  → now, continuous WAL), next scheduled run (from the timers' schedule), last verification, last
  restore drill with its duration; **retention** tiers; **recent runs** (30).
- **Source:** every job calls `infra/backup/pgbackrest/report-backup.sh` at its end, which POSTs
  the run to `/webhooks/backup-report` (bearer `NUMO9_BACKUP_REPORT_TOKEN`); the report never
  fails the job — Prometheus metrics and alerts don't depend on it.

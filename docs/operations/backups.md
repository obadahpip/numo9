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

# Backup and restore runbook (S-05-T14)

Executable steps for the backup incidents and procedures. Policy:
[backup and retention policy](backup-policy.md); system: [backup system](backups.md); keys:
[backup key management](backup-keys.md). Alerts link here from the
[alert runbook](alerts.md) (RB-15, RB-16, RB-17).

Conventions: commands run on the production app server as root in `/opt/numo9`;
`pgbr` = `docker compose -p numo9 exec -T --user postgres postgres pgbackrest --stanza=numo9`.
**Never restore over production**: every restore goes to a new instance, is checked, and only
then — with the platform owner's go-ahead — becomes production.

## 1. Backup failure { #backup-failure }

*Alerts:* `NUMO9BackupTooOld` (RB-15), `NUMO9WalArchiveStale` (RB-16),
`NUMO9BackupVerificationFailed` (RB-17); console **Operations › Backups & restores** red.

1. **Which job?** `systemctl status numo9-backup-full numo9-backup-diff numo9-backup-documents
   numo9-backup-verify`; `journalctl -u <unit> -n 200`; the console's recent runs (detail).
2. **Repository reachable?** `pgbr check` and `pgbr info`.
   - `HTTP 403 / SignatureDoesNotMatch` → the Object Storage key was rotated or revoked: put the
     current key in SOPS, deploy, rerun.
   - `unable to find primary cluster` / connection errors → Postgres down (RB-09) first.
   - timeouts → Hetzner Object Storage status page; retry later; WAL queues locally
     (`archive-push-queue-max` 4 GiB) — watch disk (RB-12).
3. **WAL archiving failing** (RB-16): Postgres log `archive command failed`; fix the cause, then
   `pgbr check` until `WAL segment … successfully archived`. Never delete files in `pg_wal`.
4. **Rerun the missed backup:** `infra/backup/pgbackrest/run-backup.sh diff` (or `full` if the
   last full is older than 7 days); check the metric and the console tile turn green.
5. **Verification failed** (RB-17): read the reason in the job log —
   - restore failed → rerun `infra/backup/verify/verify-backup.sh`; still failing → take a new
     **full** backup and verify it (a backup that can't be restored doesn't count);
   - unbalanced books / changed checksum / shrunk table → **stop and escalate**: either the
     backup or production data is damaged. Compare production with the restored copy before any
     change; open an incident.
6. **Documents backup failed:** `infra/backup/restic/run-restic.sh` by hand; `restic snapshots`;
   repository lock left by a crash → `restic unlock` (only when no restic runs).
7. Record what happened in the incident log; if backups were missing more than 24 h, tell the
   platform owner (the RPO was not met for that window).

## 2. Point-in-time restore (PITR) { #pitr-restore }

When: data damaged or deleted by mistake at a known time (a bad import, a wrong bulk action);
the rest of the database must stay as it is now.

1. **Pick the moment** just before the damage: the audit log (A-04) and the job dashboard give
   the exact time of the action or of the import job's start (mid-import: choose the second
   before the import started, then re-run the import on the restored data if it was wanted).
2. **Restore to a new instance** at that time:
   `infra/backup/restore/restore_drill.sh --pitr "2027-02-15 10:29:59+00" --baseline <dir> --keep`
   (it provisions a new server, restores latest and the chosen time, and keeps the server with
   `--keep`), or by hand on a scratch container:
   `pgbackrest --stanza=numo9 --repo=1 --archive-mode=off --type=time
   --target="2027-02-15 10:29:59+00" --target-action=promote restore`.
3. **Check** the restored copy: the damaged records are as before the incident (query them),
   trial balance of the affected organisation as expected (`infra/backup/restore/tb.sql`).
4. **Repair production, not replace it** (normal case): export the affected rows from the
   restored copy and re-apply them through the application (re-import, reversal journals,
   restore of soft-deleted records) — posted journals are never edited in place.
5. **Whole-database rollback** (only when the damage is broad and the platform owner approves in
   writing): announce downtime, put the app in maintenance, take a final backup of the current
   state, then promote the restored instance as in §3 steps 5–7 (data written after the PITR
   moment is lost — list it for the Client).
6. Destroy the scratch server (`hcloud server delete …`) and record the restore in the incident.

## 3. Full restore (server or database lost) { #full-restore }

RTO < 1 hour (policy §1). Proven by the restore drill (S-05-T07 / T08).

1. **Declare the incident**, status page "major outage", tell the platform owner.
2. **New server** in `hel1` from infrastructure as code (`infra/terraform`, S-02) or by hand
   (production size); attach a new volume for PostgreSQL.
3. **Keys:** deploy decrypts the SOPS environment (operators' age keys). SOPS identities lost →
   the Client's escrow file + escrow key ([backup keys §5](backup-keys.md#5-key-loss)).
4. **Restore the database:** build `infra/backup/postgres` image; `pgbackrest --stanza=numo9
   --repo=1 --type=default --target-action=promote restore` (latest: end of the WAL archive);
   `repo1` (hel1) unavailable → `--repo=2` (fsn1 off-site copy).
5. **Check before opening:** `tb.sql` tie-out of every organisation against the last verified
   state (and the go-live baseline for its date); `verify.sql` balanced books; row counts not
   below the last verification's.
6. **Start the stack** (`infra/deploy/deploy.sh <current tag>`), re-enable archiving to a **new
   repository path** if the old repository's integrity is in doubt, run `stanza-create` +
   `run-backup.sh full` at once.
7. **Documents:** `restic restore latest --target /var/lib/numo9/files-mirror` then
   `rclone sync` back into a new `files` bucket (or the old one if intact); spot-check files.
8. **DNS:** point the Primary IP at the new server if it changed; wait for TLS.
9. Synthetic check green (RB-25), console status green; status page resolved; post-mortem with
   the measured restore time.

## 4. Key rotation { #key-rotation }

Full procedure and the escrow drill: [backup key management §4](backup-keys.md#4-rotation).
Checklist:

- [ ] new key in SOPS (`infra/secrets/secrets.sh edit prod`), deployed;
- [ ] restic: `restic key add` → deploy → `restic key remove <old>`;
- [ ] pgBackRest cipher: new `repo1-path` + `stanza-create` + full backup + verification green;
      old path removed only after 35 days;
- [ ] Object Storage keys: new key, deploy, one backup run OK, old key deleted;
- [ ] new escrow copy created and handed to the Client; `escrow.sh verify` with the Client's key
      prints `escrow: OK`;
- [ ] rotation recorded (date, who, fingerprints — never keys).

## 5. Scale degradation { #scale-degradation }

*Signals:* `NUMO9ReportLatencyHigh` (RB-05), `NUMO9DashboardLatencyHigh` (RB-06),
`NUMO9ApiLatencyHigh` (RB-04), the nightly scale job's trend missing a target
([scale target](../perf/scale-target.md)).

1. **Where?** Grafana `numo9-api` slowest views; Tempo `report.run` traces (organisation, report,
   `cache_hit`); one large organisation or all?
2. **Database:** `numo9-database` dashboard — connections, replica lag, TPS; on the primary
   `SELECT query, calls, mean_exec_time FROM pg_stat_statements ORDER BY total_exec_time DESC
   LIMIT 20` (enable the extension if missing); `EXPLAIN (ANALYZE, BUFFERS)` the slow query.
3. **Usual fixes, in order:**
   - missing index → add it in a migration (`CREATE INDEX CONCURRENTLY` in production);
   - partition pruning lost (query without `organisation_id`) → fix the query (ADR-0005);
   - report not cached / cache churn → check the ledger version key (K-07-T13);
   - reports on the primary → route report reads to the replica (`numo9.replica.using_replica`;
     the report engine doesn't do it yet — S-05-T12 item);
   - autovacuum behind on `ledger_journalline` partitions → `VACUUM (ANALYZE)` the partition,
     tune autovacuum for it;
   - CPU / memory saturated → scale the server type (Hetzner rescale, a few minutes of downtime).
4. **Confirm** with the k6 scenario of the slow path (`tests/perf/scale-*.js`) on staging before
   and after; record the change in the scale report.

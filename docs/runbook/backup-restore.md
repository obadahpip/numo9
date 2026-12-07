# Backups and restore

Policy (S-05): continuous WAL archiving plus scheduled full and differential backups of
PostgreSQL to object storage (`hel1`, encrypted), an encrypted off-site copy (`fsn1`), document
storage backed up separately, retention of at least six years for yearly archives (CRA), RPO
≤ 5 minutes, RTO < 1 hour ([ADR-0002](../adr/0002-hetzner-helsinki-hosting.md)). The tooling and
schedules are described in the operations pages of the backup system; this chapter is the
procedure.

!!! warning "Never restore over production"
    A restore always goes to a **new** database instance. Production is switched to it only
    after verification and with the project lead's written go-ahead.

## A backup failed or is late { #backup-failed }

1. Check the last successful backup time and the WAL archive status (Console › Operations ›
   Backups; the backup tool's `info` and `check` commands on the database host).
2. Common causes: object-storage credentials rotated, bucket quota, disk full on the database
   volume (WAL piling up because archiving fails), network to object storage.
3. Fix the cause, run a backup by hand, confirm the next scheduled run and the verification job
   succeed. If WAL archiving was broken, the point-in-time window has a gap: note it in the
   incident and take a full backup at once.

## Restore to a point in time (PITR) { #pitr }

Use when data was damaged at a known time (a bad script, a wrong bulk action):

1. Freeze: stop the workers and put the app in maintenance (or read-only) so no new damage occurs.
2. Choose the target time **just before** the damage (from the audit log / logs, in UTC).
3. Provision a new PostgreSQL instance and restore the latest full backup before that time with
   recovery to the target time.
4. Verify on the restored copy: trial balance of affected organisations, row counts, the damaged
   records look right. Compare with the go-live baseline checksums where relevant.
5. Decide with the project lead: switch the app to the restored database (data entered after the
   target time is lost — list it), **or** copy only the repaired records back into production
   with a reviewed script (usually preferred for one organisation).
6. Record the restore in the incident review: target time, duration, data lost, verification.

## Full restore (database lost) { #full-restore }

Restore the latest backup to a new instance, replay WAL to the end, verify (as above), point the
app at it, start workers, run the smoke suite. The timed restore drill (`restore_drill.sh`)
rehearses exactly this; its last duration must stay under one hour.

## Documents (object storage) { #documents }

Restore a deleted or overwritten file from bucket versioning first; if the bucket itself is lost,
restore from the separate documents backup to a new bucket and switch the storage settings.

## Keys { #keys }

Backups are useless without their encryption keys: the keys are in the secrets store with an
escrow copy held by the client. Test-decrypt with the escrow key at every restore drill.

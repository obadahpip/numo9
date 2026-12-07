# Incident response

## Severity { #severity }

| Severity | Examples | Response |
|---|---|---|
| SEV-1 | Platform down; data loss or corruption suspected; data exposed to the wrong organisation; deploy exit code 3 | Page on-call now; project lead informed within 15 min; status page updated within 30 min |
| SEV-2 | A module down (payroll, tax returns, payments) or wrong figures for several organisations | On-call within 30 min; status page if customers notice |
| SEV-3 | One organisation affected, or a degraded feature with a workaround | Next working hours |
| SEV-4 | Cosmetic | Backlog |

## Roles { #roles }

- **Incident lead** — decides, keeps the timeline, asks for help. Not the person typing commands.
- **Operator** — runs the commands, says each one before running it.
- **Communicator** — status page, client contact, support replies (templates below).

One person can hold several roles in a small incident; in a SEV-1 split them.

## Steps { #steps }

1. **Acknowledge** the alert or report; open an incident note (time, who, what is seen).
2. **Assess** severity with the table above. When in doubt, pick the higher one.
3. **Stabilise before fixing**: roll back the last deploy ([Deploy and rollback](deploy-and-rollback.md#rollback)),
   turn off the feature flag, pause the failing job, scale workers ([Scaling](scaling.md)).
4. **Protect data**: if corruption or a cross-organisation exposure is suspected, stop writes to
   the affected area (feature flag, read-only, maintenance page) and take a database snapshot
   before any repair ([Backups and restore](backup-restore.md)).
5. **Fix** with the alert's runbook entry ([Responding to alerts](alert-response.md)).
6. **Verify**: smoke suite green, dashboards back to normal for 30 minutes.
7. **Close** and write a blameless review within 3 working days for SEV-1/2: timeline, impact
   (organisations, duration, data), cause, what went well, actions with owners.

## Communication { #communication }

| Audience | When | What |
|---|---|---|
| Project lead | SEV-1/2 at once | Severity, impact, next update time |
| Affected organisations (owners) | SEV-1/2 when customer-visible | Status page + in-app notice: what doesn't work, workaround, next update |
| Profitex (client) | SEV-1 within 1 hour; daily summary otherwise | Plain-language impact and actions |
| Privacy breach | Personal information exposed | Project lead decides on PIPEDA breach notification (real risk of significant harm) with the client; keep the breach record |

Never put personal data, SINs, bank numbers or secrets in incident notes, tickets or chat.

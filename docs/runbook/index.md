# Runbook

Procedures for operating Numo9 in production: what to do, in which order, how to check it
worked and how to undo it. Each chapter is written so that an engineer who did not build the
feature can follow it at 3 a.m.

| Chapter | When to open it |
|---|---|
| [Incident response](incident-response.md) | Something is broken: severity, roles, steps, communication |
| [Responding to alerts](alert-response.md) | An alert fired: common procedure and first steps per alert class |
| [Deploy, rollback and migrations](deploy-and-rollback.md) | Releasing, undoing a release, writing safe migrations |
| [Scaling and performance](scaling.md) | Slow pages, queue lag, capacity before a big client |
| [Backups and restore (PITR)](backup-restore.md) | Backup failed, data damaged, database lost |
| [Secret rotation](secret-rotation.md) | Planned rotation, someone leaves, a key leaked |
| [Stripe webhook replay](stripe-webhook-replay.md) | Stripe events failed or not processed |
| [Tax-payment provider outage](tax-provider-outage.md) | The tax-payment provider is down |
| [CRA tables and rates update](cra-tables-update.md) | January/July payroll editions, rate changes (warranty quarterly updates) |
| [Statutory calendar](statutory-calendar.md) | What statutory data changes when over the next 12 months |
| [Cut-over and rollback](cutover.md) | The go-live cut-over: steps, owners, checks, rollback per step |
| [Production data access](data-access.md) | Reading production data for a ticket: authorisation, just-in-time read-only role |
| [Hypercare templates](hypercare-templates.md) | Daily log, incident report, blameless PIR, release notes, closing log |
| [Hypercare and warranty](hypercare.md) | The two hypercare windows and the warranty: roles, overlap hours, severity targets, escalation |
| [Operations runbook (billing, payments, tax-payment incidents)](../operations/runbook.md) | Detailed Stripe billing, online payments and tax-payment provider incidents (Phases 0–4) |

Alert rules link to their entries; CI (`tools/docs/check_runbook_links.py`) fails when a rule has
no runbook link or the page or anchor doesn't exist.

## Conventions

- **Severity:** SEV-1 platform down or data at risk · SEV-2 a module down or wrong figures for
  several organisations · SEV-3 one organisation or a degraded feature · SEV-4 cosmetic.
- **Authorisation:** every production write (deploy, restore, data fix) needs the project lead's
  go-ahead, recorded in the incident or change ticket.
- **Never** paste secrets, SINs, bank numbers or customer data into tickets, chat or this site.
- Commands are shown for the production host layout of ADR-0002 (Docker Compose behind Caddy);
  `<placeholders>` are filled in from the secrets store, never from this page.

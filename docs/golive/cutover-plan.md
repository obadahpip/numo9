# Cut-over plan

How Profitex and the pilot client move from Xero to Numo9 in production (Phase 5, T-05):
timeline, owners, the go/no-go criteria, the rollback for each step and who is told what, when.
The step-by-step technical procedure is the [cut-over runbook](../runbook/cutover.md); the
**Cut-over checklist** screen (Console › Go-live) is seeded from it and records who did each
step and when.

!!! warning "Nothing runs without the project lead's authorisation"
    The go/no-go decision (CO-00) is recorded on the checklist. Every rollback is the project
    lead's decision. Xero stays the system of record until the parallel period reconciles
    (Agreement 7.6).

## Owners { #owners }

Names are filled in by the project lead before rehearsal 1 and kept on the checklist.

| Role | Responsible for | Name |
|---|---|---|
| Project lead (GMA) | Go/no-go, authorisations, rollback decisions, client contact | _to be named_ |
| DevOps (GMA) | Production infrastructure, deploy, DNS and mail, backups, monitoring | _to be named_ |
| Migration lead (GMA) | Xero exports, imports, tie-outs, exceptions | _to be named_ |
| Profitex reviewer | Checks tie-outs, signs off each organisation, parallel-run review | _named by Profitex_ |
| Communicator | Status page, messages to users, hypercare schedule | _to be named_ |
| Support (hypercare) | First line during week 9 | _rota_ |

## Timeline { #timeline }

| When | What | Owner |
|---|---|---|
| Week 8, day 1–3 | Production infrastructure, configuration, DNS, mail, Stripe live, tax-payment route (T-05-T03…T08) | DevOps |
| Week 8, day 3 | Security gate on production (T-05-T09) | DevOps |
| Week 8, day 4 | **Rehearsal 1** on staging: the whole checklist, both organisations imported from scratch, every step timed (T-05-T10) | All |
| Week 8, day 4 (evening) | Fixes from rehearsal 1 | GMA |
| Week 8, day 5 (morning) | **Rehearsal 2** incl. the rollback drill of the deploy step (< 15 min) (T-05-T11) | All |
| Week 8, day 5, 12:00 | **Go/no-go meeting** (T-05-T12) | Project lead + Profitex |
| Week 8, day 5, 13:00 – 19:00 | **Cut-over window**: steps CO-01 … CO-13 of the runbook | All |
| Week 8, day 5, 19:00 | "You're live" messages; hypercare starts | Communicator |
| Week 9 | Parallel GST/HST period and parallel pay period in Xero/legacy and Numo9; [reconciliation report](parallel-run.md) (T-05-T20…T22) | Migration lead + Profitex |
| End of week 9 | Acceptance package and written acceptance request (T-05-T24) | Project lead |

Planned durations per step are in the runbook table; after each rehearsal they are replaced with
the measured times.

## Go/no-go criteria { #go-no-go }

All must be **yes**; any **no** means no-go and a new date.

| # | Criterion | Evidence |
|---|---|---|
| G1 | UAT sign-off sheet signed by Profitex (all rows passed or minor defects agreed) | Signed sheet export |
| G2 | Rehearsal 2 completed with no open blocking issue; rollback drill < 15 min | Rehearsal report |
| G3 | Both organisations tie out to **0.00** on staging from fresh exports | Tie-out reports |
| G4 | Every alert class fired and was received during the S-04 drill | Drill report |
| G5 | Backups running, PITR window healthy, restore drill < 1 hour (S-05) | Backup page + drill report |
| G6 | Scale target met (500 organisations × 100k lines, report p95 < 3 s) | S-06 report |
| G7 | Production security gate: no high findings | Scan reports |
| G8 | Client's written acknowledgement of data residency per ADR-0002 on file | Signed letter |
| G9 | Named owners present for the whole window; client reviewer available | Checklist |

## Rollback per step { #rollback }

Every step of the runbook has its rollback beside it; the summary:

| Steps | If it fails | Rollback | Who decides |
|---|---|---|---|
| CO-01 Freeze | — | Lift the freeze | Project lead |
| CO-02/03 Baseline, deploy | Health gate or smoke fails | Automatic switch back, or redeploy the previous tag; restore the CO-02 snapshot if the schema is wrong | DevOps, lead informed |
| CO-04/05 Reference data, accounts | Checksums differ, sign-in fails | Remove the seeded rows / deactivate accounts (fresh database) | DevOps |
| CO-06…08 Exports and imports | Tie-out ≠ 0.00 | Undo the batch, fix mappings, re-import; if unsolved in the window → **abort** | Migration lead, then project lead |
| CO-09 Sign-off | Reviewer refuses | Nothing finalised; fix or abort | Project lead |
| CO-10…12 Baseline, integrations, verification | Webhooks or smoke fail | Fix within 30 min, else switch payments off and keep organisations read-only; users stay on Xero | Project lead |
| After CO-13 | Any defect | Fix forward; Xero remains the record until the parallel period reconciles | Project lead |

**Abort:** users continue in Xero, the freeze is lifted, production organisations stay
unfinalised, a new window is set. Nothing is lost: Xero is never changed by the cut-over.

## Communication plan { #communication }

| When | Who is told | What | Channel | By |
|---|---|---|---|---|
| T − 5 working days | Profitex staff, pilot client owner | Cut-over date and window, the Xero freeze, what to finish in Xero before | Email + meeting | Project lead |
| T − 1 day | Same | Reminder; training library and quick-reference cards | Email | Communicator |
| Go/no-go (T, 12:00) | Profitex decision-maker | Decision and reasons | Meeting, minutes | Project lead |
| Freeze start (CO-01) | All Xero users of both organisations | "Stop entering in Xero now; you'll hear from us by 19:00" | Email + chat | Communicator |
| Each hour of the window | Profitex reviewer | Progress against the checklist | Chat | Project lead |
| Tie-outs ready (CO-07/08) | Profitex reviewer | Reports to review and sign | Email with reports | Migration lead |
| Abort (if any) | Everyone told at freeze start | Stay on Xero; new date to follow | Email + chat | Project lead |
| Live (CO-13) | Owners and users of both organisations | "You're live": how to sign in, 2FA, training links, support contact, hypercare hours | In-app notification + email | Communicator |
| Week 9 daily | Profitex | Hypercare summary: issues, fixes, parallel-run status | Email | Project lead |
| End of parallel period | Profitex decision-maker | Reconciliation report and acceptance request | Email + meeting | Project lead |

Messages never contain passwords or personal data; sign-in links are sent by Numo9's invitation
emails.

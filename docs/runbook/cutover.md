# Cut-over and rollback

The technical procedure for the go-live cut-over (Phase 5, T-05): every step in order with its
owner, planned duration, the check that proves it worked and the rollback if it didn't. The
timeline, go/no-go criteria and communication plan are in the [cut-over plan](../golive/cutover-plan.md).
The **Cut-over checklist** screen (Console › Go-live) is seeded from the table below
(`manage.py seed_cutover_checklist`): keep the step ids stable — the seed updates steps by id.

!!! warning "Authorisation"
    No step runs without the project lead's go-ahead, given at the go/no-go gate (CO-00) and
    recorded on the checklist. Production writes are logged on the checklist with who and when.

## Roles { #roles }

| Role | Who (named in the cut-over plan) |
|---|---|
| Project lead | Authorises go/no-go and every rollback |
| DevOps | Infrastructure, deploy, DNS, backups |
| Migration lead | Xero exports, imports, tie-out |
| Profitex reviewer | Checks tie-outs and signs off each organisation |
| Communicator | Status page and messages to users |

## Steps { #steps }

<!-- The checklist seed reads this table: | id | phase | step | owner | minutes | check | rollback | -->

| Id | Phase | Step | Owner | Min | Check | Rollback |
|---|---|---|---|---|---|---|
| CO-00 | Gate | Go/no-go: UAT signed, rehearsal clean, alerts tested, backup + restore drill done, scale target met | Project lead | 30 | Decision recorded on the checklist | Not started — nothing to undo |
| CO-01 | Freeze | Announce the freeze; Xero becomes read-only for the cut-over window (no new entries) | Communicator | 15 | Freeze message sent; Xero users confirmed | Lift the freeze message |
| CO-02 | Baseline | Snapshot of the production database (empty platform data) and object storage | DevOps | 15 | Backup listed with checksum | — |
| CO-03 | Deploy | Deploy release tag `v1.0.0` to production (approval gate) | DevOps | 20 | `deploy.sh` exit 0; health green; smoke suite green | Redeploy the previous tag or restore CO-02 snapshot (< 15 min) |
| CO-04 | Reference data | Seed tax codes, CCA classes, CRA payroll tables, packages and prices from the client | DevOps | 20 | Reference-data checksums equal staging's | Delete the seeded rows (fresh database) or restore CO-02 |
| CO-05 | Accounts | Create the Profitex practice, organisations, users (2FA enforced for platform owner and practice admin) and subscriptions | Migration lead | 30 | Users sign in with 2FA | Deactivate the users and organisations created |
| CO-06 | Exports | Take the final Xero exports at the cut-over date for both organisations; store with SHA-256 checksums | Migration lead | 30 | Files and checksums stored | Repeat the export |
| CO-07 | Import Profitex | Dry run → import → tie-out → exceptions report | Migration lead | 60 | Tie-out difference 0.00 at the conversion date and every month-end | Undo the import batch (before finalise), fix, re-import |
| CO-08 | Import pilot | Same steps for the pilot client | Migration lead | 60 | Tie-out difference 0.00 | Undo the import batch |
| CO-09 | Sign-off | Profitex reviewer checks both tie-outs and exceptions; finalise both organisations with lock dates at the conversion date | Profitex reviewer | 30 | Both organisations finalised; lock dates set | Before finalise: undo. After finalise: corrections by journal only |
| CO-10 | Baseline | Go-live baseline: full-ledger export (CSV/JSON), database snapshot, SHA-256 checksums in the backup bucket | DevOps | 20 | Checksums verified from the bucket | Repeat |
| CO-11 | Integrations | Stripe live keys and webhooks, tax-payment route per ADR-0017, mail DNS verified | DevOps | 30 | Live webhook received and verified; test email passes DMARC | Switch the organisations' online payments off; route stays assisted |
| CO-12 | Verify | Production smoke suite on the smoke organisation; monitoring dashboards green for 30 min | DevOps | 40 | All smoke tests pass; no alert | Rollback decision by the project lead (below) |
| CO-13 | Go live | "You're live" notifications; support contact; hypercare schedule published; Xero stays the system of record until the parallel period reconciles | Communicator | 15 | Messages sent | — |

## Rollback plan { #rollback }

| Failure found at | Decision | Action |
|---|---|---|
| CO-03/CO-04 (deploy or reference data) | DevOps, then inform the lead | Redeploy the previous tag; if the schema is wrong, restore the CO-02 snapshot to a new instance and switch |
| CO-07/CO-08 (tie-out not 0.00) | Migration lead | Undo the batch, find the difference (*Explain this difference*), fix mappings, import again; if not solved within the window → **stop**: organisations stay on Xero, cut-over moves to the next window |
| CO-09 refused by the reviewer | Project lead | As above; nothing is finalised |
| CO-11/CO-12 (integrations, smoke) | Project lead | Fix forward if under 30 min; otherwise switch payments off, keep the organisations read-only, users stay on Xero, retry next window |
| After CO-13 | Project lead | No database rollback: Xero is still the system of record during the parallel period; fix forward with journals |

**Abort criterion:** if the tie-outs are not 0.00 and signed by the end of the window, the
cut-over is aborted: the freeze is lifted, users continue in Xero, the production organisations
are left unfinalised (or removed) and a new date is set. Nothing is lost — Xero was never changed.

## Rehearsal { #rehearsal }

Run the whole table twice on staging before go-live (T-05-T10/T11), timing each step on the
checklist screen and drilling the rollback of CO-03 (target < 15 minutes). Record the timings and
issues in the rehearsal report; adjust the *Min* column from the measured times.

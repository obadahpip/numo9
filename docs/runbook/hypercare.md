# Hypercare and warranty

How GMA runs the two hypercare windows after go-live and the 12-month warranty that follows
(Hypercare plan T-05H; Agreement GMA-PFX-2026-003-A 5.3, 12.1–12.6, §14, 15.1). This page is the
plan the on-call engineer works from: when the windows run, who does what, when GMA and the client
overlap, and how a problem climbs the escalation path.

!!! note "Status of this plan"
    Proposed by GMA. It becomes binding when the project lead and the client's decision-maker
    approve it at the hypercare kickoff (T-05H-T01, T-05H-T03). The contact names and phone numbers
    live in the contact and escalation matrix (T-05H-T02), never on this site.

## Windows { #windows }

| Window | Starts | Length | Scope | Ends with |
|---|---|---|---|---|
| **Window 1** (week 9) | Go-live day (T-05 cut-over complete, TB 0.00 for Profitex and the pilot organisation) | 5 business days (one week, Agreement 5.3) | Web app, client portal, website, payroll, payments, tax payments | Closing log 1 accepted by the client (or deemed accepted after 10 business days) |
| **Window 2** (week 13) | Day the iOS and Android apps are published (Y-04) | 5 business days | Mobile apps **and** the web app | Closing log 2: crash-free sessions ≥ 99 %, all Sev-1/2 closed or with an agreed workaround |
| **Warranty** | Go-live day | 12 months (Agreement 12.1) | Defects, minor adjustments, quarterly statutory data updates, store-compliance updates | End-of-warranty summary (month 11, Agreement 12.6) |

During a window GMA watches production every business day (alerts, nightly integrity results,
the exceptions engine on Profitex and the pilot organisation) and publishes a **daily hypercare
log** by 17:00 ET (`python manage.py hypercare_daily_log`, [templates](hypercare-templates.md)).
Open items at the end of a window move to the warranty register with their severity and target
release.

## Roles { #roles }

| Role | Who | Does | Doesn't |
|---|---|---|---|
| **Incident lead** | GMA project lead (backup: the GMA engineer named in the rota) | Owns every Sev-1/Sev-2 from acknowledgement to closing; decides severity changes, workarounds, rollbacks and hot-fix releases; authorises production deploys and data fixes; keeps the timeline | Type the commands |
| **On-call engineer** | One GMA engineer per day (rota in the contact matrix, T-05H-T02), separate from the Phase 6 team (risk 9) | Watches alerts and the support queue, acknowledges and triages tickets with the [severity matrix](#severity), reproduces, fixes on `fix/<issue>-<short>`, runs data fixes only through `manage.py data_fix` | Deploy to production or touch production data without the incident lead's go-ahead and a ticket |
| **Communications** | GMA project lead, or the engineer the lead names for the incident | Incident banner and status page, replies to the reporter, client updates at the agreed times, the daily log | Promise dates the incident lead has not agreed |
| **Client decision-maker** | Named by Profitex (contact matrix) | Confirms severities, authorises production data access (Agreement §14), accepts closing logs and PIRs | — |

One person may hold several roles in a small incident; for a Sev-1 the incident lead and the
on-call engineer are always two people.

## Hours and the SLA clock { #hours }

- **SLA clock:** Eastern Time (America/Toronto) business days — Monday to Friday, 09:00–17:00 ET,
  excluding Ontario statutory holidays (the N-13 holiday tables, `ON`). One business day = 8
  business hours. The SLA timer service computes every deadline this way.
- **GMA hours:** Amman (Asia/Amman, UTC+3 all year).
- **Overlap window:** **08:00–12:00 ET** on business days — 15:00–19:00 Amman while Toronto is on
  daylight time (EDT), 16:00–20:00 Amman while it is on standard time (EST). The overlap is
  defined in ET, so it never moves for the client.
- **On-call:** outside the overlap window the on-call engineer carries the pager for **Sev-1
  only** (Alertmanager → phone/Telegram), including weekends and holidays. Sev-2 to Sev-4 wait
  for the next business hours.

## Severity and targets { #severity }

The severity matrix proposed for hypercare and warranty (confirmed with the client at kickoff,
T-05H-T03). It extends the operational severities of [Incident response](incident-response.md#severity)
with response targets.

| Severity | Definition | Acknowledge | Workaround / fix |
|---|---|---|---|
| **Sev-1 Critical** | Posting, payroll, billing, payments or data integrity affected; production down; data leak | ≤ 1 h in the overlap window, ≤ 4 h otherwise — never more than 1 business day | Worked continuously as first priority; workaround ≤ 8 h; fix ≤ 2 business days |
| **Sev-2 High** | Major function unusable, no workaround | ≤ 1 business day | Fix ≤ 5 business days |
| **Sev-3 Medium** | Function impaired, a workaround exists | ≤ 1 business day | Next scheduled release |
| **Sev-4 Low** | Cosmetic, question or suggestion | ≤ 1 business day | Backlog or warranty adjustment |

Every defect is acknowledged within one business day (Agreement 12.1, Quotation §08). Minor
defects do not block acceptance (Agreement 7.5).

**Classification rules (edge cases)**

- Caused by a third-party service (Stripe, the tax-payment provider, email delivery): triaged and
  given a workaround like any defect, then classified as a third-party failure under 12.4.
- Really a change request (new behaviour, not a refinement of a Schedule A module of comparable
  effort to a task card): logged in the warranty register as a change request (12.3, §11).
- The reporter's own data was wrong: guidance to the reporter, not a defect (12.4).
- Sev-1 on a weekend or holiday: the pager, not the queue.

## Escalation path { #escalation }

```
Reporter (in-app "Report a problem", portal, email)
   │  ticket in GitHub "Hypercare" board, SLA clock starts
   ▼
On-call engineer ── acknowledges, triages (severity), reproduces
   │  Sev-1, or a Sev-2 that will miss its fix target, or 30 minutes without progress
   ▼
Incident lead (GMA project lead) ── decides workaround / rollback / hot-fix, opens the incident,
   │                                 publishes the banner, informs the client
   │  Sev-1 not stabilised within 2 h, data exposure, or a decision that needs the client
   ▼
Client decision-maker  +  GMA CEO
```

| Trigger | Escalate to | Within |
|---|---|---|
| New Sev-1 (alert or ticket) | Incident lead (page) | 15 min |
| Sev-1 customer-visible | Client decision-maker (phone, then email) | 1 h |
| Ticket at risk (amber on the SLA dashboard) | Incident lead | Same business day |
| SLA breached (red) | Incident lead → client in the daily log | Same business day |
| Personal information exposed | Incident lead → client decision-maker (PIPEDA breach decision, [Incident response](incident-response.md#communication)) | At once |
| Production data access needed | Client decision-maker authorises ([Production data access](data-access.md)) | Before any access |

The 30-minute principle (Rule 6): when an engineer has worked 30 minutes on a Sev-1 without a
confirmed hypothesis, they stop, write down what they know and call the incident lead.

## Daily routine during a window { #daily }

| ET | Amman (EDT / EST) | What |
|---|---|---|
| 08:00 | 15:00 / 16:00 | Overlap starts: read the nightly integrity results, open alerts, the support queue (Console › Support); acknowledge everything new |
| 08:00–12:00 | 15:00–19:00 / 16:00–20:00 | Triage with the client; Sev-1/2 worked first |
| 12:00 | 19:00 / 20:00 | Overlap ends; the on-call engineer keeps the Sev-1 pager |
| by 17:00 | — | Daily log published (`hypercare_daily_log`), reviewed by the incident lead |

## Ticketing on GitHub { #ticketing }

Tickets are GitHub issues of the Numo9 repository, mirrored in Console › Support with their SLA
timers. Everything on GitHub is defined in the repository and applied with one script:

| What | Defined in | Applied with |
|---|---|---|
| Issue forms: Defect, Request or question, Warranty feature adjustment, Statutory data update | `.github/ISSUE_TEMPLATE/*.yml` | Live as soon as merged to `main` |
| Labels: `sev-1…4`, `type/*`, `module/*`, `status/*`, `warranty-adjustment`, `change-request`, `statutory-update`, `third-party` | `.github/labels.yml` | `GITHUB_TOKEN=… python tools/ci/github_hypercare.py labels --repo <owner/repo>` |
| "Hypercare" project board with the SLA fields (Severity, Status, Acknowledge by, Resolve by, SLA state…) | `.github/projects/hypercare.yml` | `GITHUB_TOKEN=… python tools/ci/github_hypercare.py board --owner <owner>`, then the views by hand |

Run each with `--dry-run` first. CI runs `python tools/ci/github_hypercare.py check` so a form
can't name a label that does not exist. The reporter-facing status comes from the `status/*`
labels: *Received* (no status label) → *Acknowledged* → *In progress* → *Fix released* →
*Closed* (issue closed).

## Warranty adjustments { #warranty-adjustments }

A request to change how a module works is a **warranty adjustment** when it refines an existing
Schedule A module with an effort comparable to a task card — at most 2 task cards of 1.5 h —
and a **change request** under §11 otherwise (Agreement 12.3). Requests come in through the
*Warranty feature adjustment* issue form; each opens an entry in the warranty register (`WA-n`).
At the triage meeting GMA estimates the effort and records the decision:

```bash
python manage.py warranty_register list
python manage.py warranty_register triage WA-3 --effort 2.5 --refines     # shows what 12.3 says
python manage.py warranty_register decide WA-3 --decision adjustment --by "<GMA lead>" --release 1.6.0
python manage.py warranty_register delivered WA-3 --release 1.6.0
python manage.py warranty_register export --out register-2027-01.csv       # monthly export
```

Deciding against the rule needs `--reason`; an adjustment needs its target release; a change
request turns the ticket's kind to *Change request*. The GitHub board's *Warranty register* view
shows the same tickets.

## Fixes and data corrections { #fixes }

- Each defect: its own branch `fix/<issue#>-<short>`, a reproduction test, the regression suite,
  the incident lead's approval, then release (hot-fix pipeline, [Deploy and rollback](deploy-and-rollback.md)).
- Ledger history is never edited: corrections are reversal or adjusting journals, or audited field
  updates, through `python manage.py data_fix <ticket> --org <id> --dry-run` then `--apply`; every
  audit entry carries `ticket=<id>`.
- A data fix is code: a `DataFix` registered for the ticket in
  `backend/numo9/support/datafixes/t<ticket>.py` (on the fix branch, reviewed like any change).
  `--dry-run` (the default) runs it in a rolled-back transaction and prints the diff — the
  journal lines it would post, the fields it would change; `--apply` writes it. A record of
  another organisation than `--org` is refused and nothing is written; journals themselves can't
  be edited by a fix.
- Production data is read only with the client's authorisation and a just-in-time read-only role
  that expires after 4 hours ([Production data access](data-access.md)).
- Statutory data (payroll constants, CRA tables, tax rates, CCA classes) changes only as
  effective-dated data ([CRA tables and rates update](cra-tables-update.md)), checked with
  `python manage.py statutory_diff --edition <file>`.

## Exit criteria { #exit }

A window closes when the closing log shows: every Sev-1/Sev-2 closed or with a workaround the
client agreed; 100 % of defects acknowledged within one business day; each night's integrity
results green or explained; open items moved to the warranty register; (window 2) crash-free
sessions ≥ 99 % on iOS and Android. The client confirms the closing log, or it is deemed accepted
after 10 business days.

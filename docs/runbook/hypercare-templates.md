# Hypercare templates

The documents of a hypercare window and of the warranty (T-05H-T16). Copy the template into the
ticket, the incident note or the client folder; never paste SINs, bank or card numbers or a
client's personal data into any of them. Times are Eastern Time (ET) unless written otherwise.

## Daily hypercare log { #daily-log }

Generated, then completed by the on-call engineer and reviewed by the incident lead; published
to the client by 17:00 ET:

```bash
python manage.py hypercare_daily_log --date 2026-11-10 --org <Profitex id> --org <pilot id> \
  --window 1 --day 1 --out daily-log-w1-d1.md
```

The generator fills sections 1–5 from Numo9 itself (support tickets with their SLA clocks,
Alertmanager incidents, the nightly integrity run, the exceptions engine of the organisations
watched); section 6 is written by people.

```markdown
# Hypercare daily log — window <1|2>, day <n> — <YYYY-MM-DD>
1. Summary — tickets new / acknowledged / resolved today, open by severity, SLA breaches, alerts, integrity, exceptions
2. Tickets — new today; resolved today; open with their SLA state (breached and at risk first)
3. Alerts — incidents started or resolved today; still firing
4. Nightly integrity — the run of the day: every check per organisation; failing results
5. Exceptions engine — per organisation: open findings by severity, new today, last run
6. Notes and actions — decisions, workarounds agreed, follow-ups (owner, due) — written by people
```

## Incident report { #incident-report }

Opened by the incident lead at the first sign of a Sev-1 or Sev-2; updated at every
communication point ([Incident response](incident-response.md)).

```markdown
# Incident <YYYY-MM-DD>-<n>: <one-line description>
- Severity: Sev-<n>          - Status: investigating | stabilised | resolved
- Started (ET):              - Detected by: alert <name> | ticket #<n> | person
- Incident lead:             - On-call engineer:          - Communications:
- Affected: modules, organisations (count), users (count), data at risk? yes/no
- Customer-visible: yes/no — banner published at <time>; status page at <time>

## Timeline (ET)
| Time | What happened / was done | Who |
|---|---|---|

## Current workaround
## Next update due (ET)
## Tickets and journals involved (#tickets, journal numbers, data-fix tickets)
```

## Post-incident review (blameless) { #pir }

For every Sev-1 and Sev-2, shared with the client within 5 business days (T-05H-T39). Blameless:
it describes what the system and the process allowed, not who to blame.

```markdown
# Post-incident review — <incident id>: <title>
- Date of incident:          - Duration:          - Severity:
- Authors:                   - Reviewed by (incident lead):     - Shared with client on:

## Summary (three sentences a non-engineer understands)
## Impact (organisations, users, money or data affected, SLA met or missed)
## Timeline (detection → acknowledgement → stabilisation → fix → confirmation)
## Root cause (what happened, why it was possible — the five whys)
## What went well
## What was hard or slowed us down
## Fix (branch fix/<ticket>-…, reproduction test, release, data fixes with ticket= audit entries)
## Prevention (each with owner and due date)
| Action | Kind (test / alert / integrity rule / exceptions rule / process / docs) | Owner | Due |
|---|---|---|---|
```

## Release notes { #release-notes }

One per production release — hot-fix, scheduled release or statutory update.

```markdown
# Numo9 <version> — <YYYY-MM-DD>
- Kind: hot-fix | scheduled release | statutory update (edition, effective date)
- Approved by (incident lead / project lead):   - Deployed (ET):   - Rollback ready: yes

## Fixed (ticket #, severity, one line each — what the user will notice)
## Changed (warranty adjustments: register reference, Schedule A item)
## Statutory data (edition, effective date, statutory_diff summary, compliance fixtures 100 % pass)
## Data fixes run (ticket #, organisation, journals posted)
## Known issues and workarounds
## Verified after deploy (smoke suite, integrity check, the reporters' confirmations)
```

## Closing log { #closing-log }

Ends each window (T-05H-T26, T38); the client confirms it, or it is deemed accepted after 10
business days.

```markdown
# Hypercare closing log — window <1|2> (<start> – <end>)
## KPIs (from Console › Support)
| KPI | Value |
|---|---|
| Tickets received / closed | |
| Acknowledged within 1 business day | % (n of m) |
| Median time to acknowledge (business h) | |
| Resolved on time (Sev-1/2) | % |
| Open by severity at close | Sev-1 0 · Sev-2 0 · Sev-3 n · Sev-4 n |
| Nightly integrity — days all green | n of 5 (explained otherwise) |
| (Window 2) crash-free sessions iOS / Android | % / % |

## Sev-1 / Sev-2 tickets (each: fix release or agreed workaround, PIR link)
## Open items moved to the warranty register (ticket, severity, target release)
## Daily logs (links to #1–#5)
## Acceptance
- GMA project lead: <name>, <date>
- Client decision-maker: <name>, <date> — or deemed accepted on <date>
```

## Monthly warranty report { #monthly-warranty-report }

Sent to the client in the first week of each month of the warranty (T-05H-T36). Generated, then
completed and reviewed by the GMA project lead:

```bash
python manage.py warranty_report --month 2027-01 --warranty-month 2 --out warranty-2027-01.md
```

```markdown
# Monthly warranty report — <Month YYYY> (warranty month <n>)
1. Defects by severity — reported, resolved, open at month end (Sev-1…Sev-4, total)
2. SLA compliance — acknowledged within 1 business day, resolved on time, median times (business h)
3. Statutory updates — done this month; upcoming in the next 3 months (statutory calendar)
4. Warranty adjustments — delivered this month; decided this month (adjustment / change request); scheduled
5. Risks — open Sev-1/2, SLA breaches, nightly integrity failures, register entries waiting for a decision
6. Notes — client feedback and decisions; prepared by / reviewed by
```

# UAT scripts — Components J and L · Projects and time, Sheets

Projects and engagements, timesheets and time approval, time and expense to invoice (J), and
Sheets — the working-paper grid, GL-linked functions with the `book` argument, templates and
versioning, XLSX import / export (L). The Plan's J and L cards are grouped ("as v1.0"); their
own acceptance text is keyed by the first ID (J-01, L-01); the other rows quote the Phase 2 plan
cards. User guides: `docs/user-guide/projects.md`, `timesheets.md`,
`time-and-expense-invoicing.md`, `sheets.md`. Data set and conventions:
[UAT test scripts](index.md).

## J-01 · Projects / engagements (with J-02, J-03)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| J-01-AC1 | project P&L | 1. At `/o/<org>/projects` create project "UAT-DECK — Huron deck build" for Huron Builders Co-operative with tasks Design and Build.<br>2. Tag a 5,000.00 invoice line, a 1,200.00 bill line and approved time (8 h at cost 45.00) with the project.<br>3. Open the project's P&L tab (`/o/<org>/projects/<id>`) and the Project P&L report. | Automated: `backend/tests/test_projects_pnl.py` | Revenue 5,000.00, direct cost 1,200.00, time cost 360.00, margin 3,440.00 — the same on the tab and the report for the date range. | gap-51 |
| J-01-AC2 | approved billable time invoiced once only | 1. As the Employee, log 6 h billable on UAT-DECK at `/o/<org>/me/timesheets` and submit; as the Owner approve it at `/o/<org>/projects/time-approvals`.<br>2. Two testers open new invoices for Huron at the same time and pull billable items into both. | Automated: `backend/tests/test_billable_concurrency.py` | The 6 h appear on one invoice only; the second pull finds nothing (or is told the entries were just billed); the entry shows the billed badge naming the invoice. | gap-51 |
| J-01-AC3 | billed entries excluded from the next pull | 1. Approve the invoice with the 6 h.<br>2. Start another invoice for Huron and pull billable items. | Automated: `backend/tests/test_billable_pull.py` | The billed entry isn't offered again; removing the line from a draft invoice (or revising it away) releases the entry for the next pull. | gap-51 |

## J-02 · Timesheets

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| J-02-AC1 | one running timer per user; max 24 h per day; entries in locked periods refused; approver ≠ submitter; approved time recorded once and locked (phase plan J-02) | 1. At `/o/<org>/me/timesheets` start a timer on UAT-DECK › Build, start another on Design, reload the page, stop it.<br>2. Enter 25 h on one day; enter time dated in a locked period.<br>3. Submit the week and try to approve it yourself; have the Owner approve; try to edit an approved entry. | Automated: `backend/tests/test_timesheets_workflow.py` | Starting the second timer stops the first; the timer survives the reload; 25 h is refused; the locked-period entry is refused naming the lock; self-approval is impossible; approved entries are locked; the rate resolves task → project → person. | gap-51 |

## L-01 · Grid editor (with L-02 … L-04)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| L-01-AC1 | a lead schedule in the tax book equals the tax-book TB | 1. At `/o/<org>/accounting/sheets/templates` create a sheet from the lead-schedule template for 2026 with `{{book}}` = tax.<br>2. Open it (`/o/<org>/accounting/sheets/<id>`), **Refresh all**.<br>3. Compare its totals with `/o/<org>/reports/trial-balance`, book Tax. | Automated: `backend/tests/test_sheets_ledger_lead_schedule.py` | Every lead-schedule line equals the tax-book trial balance for its accounts, and the total ties. | — |

## L-02 · GL-linked functions

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| L-02-AC1 | `=GL(account, from, to, book)`, `GLBAL`, `TB`, `GLTAX`, `ASSETNBV` evaluated server-side, refresh on demand and drill to the account transactions; only accounts the user can see (phase plan L-02) | 1. In a sheet type `=GL("1010","2026-01-01","2026-12-31","tax")`, `=GLBAL("1100","2026-06-30")`, `=TB("6000:6999","2026-12-31","accounting")`.<br>2. Post a journal to 1010; check the stale indicator; **Refresh all**; click the link icon.<br>3. As a user who can't see payroll accounts, open the sheet. | Automated: `backend/tests/test_sheets_ledger_functions.py` | The values equal the GL / TB for the arguments; after the journal the values show stale until refreshed; the link opens the account transactions; hidden accounts show #NOACCESS; renumbering an account keeps the formula working. | — |

## L-03 · Templates and versioning

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| L-03-AC1 | sheet from a template for a period; snapshots on every sign-off; "Prepared by / Reviewed by" with timestamps; a sheet of a locked GL period is read-only (phase plan L-03) | 1. Sign the lead schedule off as **Prepared** (Accountant), then try **Reviewed** as the same person; review it as the Reviewer.<br>2. Open its versions; restore one as a copy.<br>3. Lock the GL to 31 Dec 2026 and try to edit the sheet. | Automated: `backend/tests/test_sheets_signoff.py` | Self-review is refused; each sign-off stores a version with who and when; the restore creates a copy; the locked-period sheet is read-only until the period is unlocked. | — |

## L-04 · Import / export

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| L-04-AC1 | XLSX import keeps sheets, formulas, number formats, merged cells and widths; export XLSX; unsupported functions flagged in an import report, not dropped (phase plan L-04) | 1. Import a client working paper (XLSX with two tabs, SUM / VLOOKUP / a merged header and one function Sheets does not support, e.g. `INDIRECT`) at `/o/<org>/accounting/sheets`.<br>2. Read the import report; export the sheet to XLSX and open it in Excel. | Automated: `backend/tests/test_sheets_xlsx_roundtrip.py` | The tabs, formulas, formats and merges come through; the report lists the `INDIRECT` cell with its value kept; the exported file opens in Excel with formulas, GL functions exported as values with a note of the formula; files over 25 MB are refused. | — |

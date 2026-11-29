# Bulk edit and bulk actions (V-03)

A practice selects many organisations in the directory and applies one action to all of them —
move to a group, add or remove tags, assign or unassign staff, change a *safe* setting, send a
message, export the list — previewed first, then run as **one background job with one outcome
per organisation** (never a silent partial failure).

## Models (V-03-T02)

| Model | Holds |
|---|---|
| `BulkJob` | practice, who started it, `action` (`group`, `tags`, `staff`, `settings`, `message`, `export`), `params`, `selection` (`{"ids": [...]}` or `{"query": {...}}` — the directory's search and filters), `status` (`preview` → `queued` → `running` → `completed` / `cancelled`), `total`, the A-08 `job_run`, the result file, timestamps and the cancel request |
| `BulkJobRow` | one per selected organisation (unique per job), `position`, `outcome` (`pending`, `succeeded`, `skipped`, `failed`, `cancelled`), `reason` code and `message`, `before` / `after` values, `processed_at` (set exactly when the outcome is final — a database check) |

Both are practice data (allow-listed in `tenancy/checks.py`), read only through the practice's
bulk API.

## Safe settings (V-03-T03)

`numo9.bulk.safe_settings.SAFE_SETTINGS` is the whitelist, in code; `clean_settings()` refuses any
other key (`400 bulk.unsafe_setting`) and validates each value (`400 bulk.bad_value`):

| Key | Value | Rule |
|---|---|---|
| `sales_terms` | `{type, days}` | A-05 terms type; 0–365 days, or day 1–31 for "of the month" types |
| `purchase_terms` | `{type, days}` | the same |
| `time_format` | `{value}` | `12h` / `24h` |
| `fiscal_year_end` | `{month, day}` | a real day of the month; organisations with posted (or reversed) journals are skipped: `fye_has_posted` |

Legal name, Business Number, currency, time zone, addresses and everything else stay one
organisation at a time.

## Preview (V-03-T04)

`numo9.bulk.preview.preview(user, practice, action, params, selection)` computes every change
**without writing** (no organisation data, no audit event, no bulk row — the test counts the SQL
writes: zero; an organisation without settings is previewed from defaults, not created):

- the **selection** is `{"ids": [...]}` (ticked rows, order kept) or `{"query": {...}}` — *select
  all matching* re-runs the directory's own `DirectoryQuery` on the server (search and filters),
  never a list of ids from the browser; at most 5,000 organisations;
- each organisation gets one line: `change` (before → after), `no_change`, or `skipped` with a
  reason — `no_access` (not in the user's directory: kept in the selection, never dropped),
  `no_permission` (the action's organisation permission, e.g. `organisation.settings.manage`),
  `not_served`, `fye_has_posted`, `no_recipients`;
- the answer has the total, the counts and the first 50 lines.

The actions (`numo9.bulk.actions`) each declare the practice permission checked once
(`practice.groups.manage` for group and tags, `practice.clients.assign` for staff,
`practice.directory.view` otherwise) and the organisation permission checked per row.

## Executor (V-03-T05)

`numo9.bulk.service`:

| Step | What happens |
|---|---|
| `create_job` | the action's practice permission, `clean` of the parameters, the preview; the `BulkJob` is stored as `preview` |
| `confirm` | the selection is resolved again, **one pending row per organisation** is created and the platform job `numo9.bulk.run` is started once (keyed by the bulk job; a second confirm answers `409 bulk.not_preview`) |
| `cancel` | sets `cancel_requested_at`; the executor stops before the next organisation — finished rows stay, the rest become `cancelled` (a job still in preview is cancelled at once) |
| `execute` | for each pending row, in order, **one transaction**: lock the row, skip it if an earlier attempt finished it, check again the directory access and permissions of the person who started the job, apply, write the outcome |

Because the change and the outcome commit together, a worker killed between rows or in the middle
of one leaves finished rows finished and the interrupted one untouched; the redelivered or retried
job (A-08) takes the pending rows — every organisation is changed exactly once. An exception in
one organisation rolls back only that organisation (`failed: error`, "Nothing was changed"); a
change already in place is `skipped: no_change`. The job ends `completed` (or `cancelled`) with
no pending row.

## Actions (V-03-T06)

| Action | Parameters | Practice permission | Per organisation | Before → after |
|---|---|---|---|---|
| `group` | `group`, `mode` `add` / `move` (leave the practice's other groups) / `remove` | `practice.groups.manage` | V-02 `add_organisation` / `remove_organisation` | group names |
| `tags` | `add`, `remove` (tag ids) | `practice.groups.manage` | V-02 `tag_organisation` / `untag_organisation` | tag names |
| `staff` | `member` (user id of a practice member), `mode` `assign` / `unassign` | `practice.clients.assign` | the organisation's practice assignment (direct access, A-01) | assigned staff names |
| `settings` | `settings` — safe settings only (T03) | `practice.directory.view` | `organisation.settings.manage` there; validated and saved (audited, A-05) | the setting values |
| `message` | `subject` (≤ 150), `body` (≤ 5,000) | `practice.directory.view` | notification `practice.message` (in-app + email, A-07) to the organisation's owners and admins; none → `skipped: no_recipients` | number of recipients |
| `export` | `format` `csv` / `xlsx` | `practice.directory.view` | the organisation's line (name, BN, status, groups, tags, staff) | the line |

`numo9.bulk.exports`: `export_file(job)` builds the export action's CSV (UTF-8 with BOM) or XLSX
from the succeeded rows; `results_csv(job)` lists every selected organisation with its outcome,
reason, message and before/after.

## API (V-03-T07)

| Method and path | Who | Answer |
|---|---|---|
| `POST /api/v1/practice/bulk` `{practice?, action, params, selection}` | directory view + the action's practice permission | `201 {job, preview}` — nothing changed yet |
| `GET /api/v1/practice/bulk/<id>` | the practice's members (directory view) | status, `total`, `done`, `percent`, `counts` per outcome, `export_ready` |
| `POST …/confirm` | the person who created it | `202` the job, queued (one row per organisation); `409 bulk.not_preview` if already applied or cancelled |
| `POST …/cancel` | the person who created it | the job, `cancel_requested` |
| `GET …/rows?outcome=&page=` | members | 100 a page, each with outcome, reason, message, before/after |
| `GET …/results.csv` | members | every organisation with its outcome |
| `GET …/export` | members | the export action's CSV/XLSX once completed (404 before) |

Status is **polled** (the progress drawer asks every second while the job runs); no server-sent
events are needed for a job of a few hundred organisations. Another practice's job is 404.

## Selection in the directory (V-03-T08)

The directory grid is selectable (row checkboxes, the page checkbox, Space and Shift+click
ranges — the `@numo9/ui` DataGrid). While rows are ticked the grid's bulk bar shows the count,
**"Select all 1,240 matching"** and the actions (`src/bulk/SelectionBar.tsx`).

`src/bulk/selection.ts` holds the selection: `{mode: "ids", ids}` for ticked rows, or
`{mode: "all", query, count}` for every organisation matching the current search, filters and
archived switch. `selectionBody()` sends the API `{"ids": [...]}` or `{"query": {...}}` — *all
matching* is evaluated again by the server, never as the browser's list of ids. Changing the
search or a filter clears an "all matching" selection (it belonged to the old query); unticking a
row turns it back into ticked ids. (The grouped view, V-02-T08, stays read-only.)

## Preview and confirm UI (V-03-T09)

`src/bulk/BulkActionDialog.tsx`, opened from the selection bar: **1 — parameters** for the
action (group and how; tags to add / remove; staff member and assign/unassign — the list comes
from `GET /api/v1/practice/staff`, V-05-T02; one safe setting and its value; subject and message;
CSV or Excel), **2 — preview**: *Nothing has changed yet*, the server's counts (will change /
no change / skipped), the diff table (organisation, change or the reason it is skipped, current →
new per field) for the first 50 lines, "Showing 50 of 1,240". *Apply to N organisations*
confirms the job (`POST …/confirm`) and hands it to the progress drawer; *Back* returns to the
parameters. A refusal of the API (`bulk.bad_action`, `bulk.unsafe_setting`, …) is shown in the
dialog.

## Progress drawer and results (V-03-T10)

`src/bulk/BulkProgressDrawer.tsx` opens when a job is confirmed: status, a progress bar
(`role=progressbar`, done of total), live counters — succeeded, skipped, failed, waiting — from
`GET /api/v1/practice/bulk/<id>` polled every second while the job is queued or running, and
*Cancel the rest*. When the job ends the drawer lists the results (`…/rows`, filter chips All /
Succeeded / Skipped / Failed / Cancelled), each organisation with its outcome and reason, links
the results CSV (and the export file of an export) and the directory reloads. Closing the drawer
doesn't stop the job (it is also in the job tray).

## Audit per organisation (V-03-T11)

Each organisation the job changes gets one event in **its own** audit log, written in the row's
transaction: `bulk.<action>.applied` ("Settings changed in a bulk action", "Tags changed in a bulk
action"…), `actor_kind = user` with the person who started the job (not "System: …"), the changes
field by field (before → after) and `meta.bulk_job_id` / `meta.bulk_action`. The row runs inside
an `audit_context` naming that person, so the services' own events (the settings change, the tag
added…) are attributed the same way and carry `bulk_job_id` too. Skipped and failed organisations
get no event (nothing changed). 200 organisations → 200 events (test).

## Load test (V-03-T12)

`backend/tests/test_bulk_load.py` runs a 200-organisation tag job the way a worker does (the
captured A-08 message delivered to `numo9.bulk.run`), with 10 organisations already tagged, one no
longer served, one whose change raises, and a worker killed after 100 organisations, then
redelivered. Result: **0 rows without an outcome** (none pending, every `processed_at` set),
188 succeeded / 11 skipped / 1 failed = 200, each organisation tagged exactly once, inside the
60-second budget.

## Inside one organisation: bulk actions on invoices (D-09-T04)

The invoices list reuses the pattern for its own bulk bar — **approve, send, send statements,
export, print** — inside one organisation (`numo9.sales.bulk`):

| Model | Holds |
|---|---|
| `SalesBulkJob` (organisation data) | `action`, `status` (`queued` → `running` → `completed`), `total`, the A-08 `job_run`, who started it, timestamps |
| `SalesBulkJobRow` | one per selected invoice — per customer for *send statements* — with `position` (the order selected), `invoice` / `contact`, `label` (the current revision's number, or the customer), `outcome` (the V-03 `RowOutcome` values), `reason`, `message`, `result` (what the export/print keeps) and `processed_at` |

`create_job` checks the action's organisation permission (`sales.invoices.approve`, `.send`,
`contacts.contacts.manage`, `.view`), refuses any id that isn't an invoice of the organisation
(never a silent skip) and starts the job `numo9.sales.bulk` keyed by the job. The executor is
V-03's: each row in one transaction with the row locked, finished rows never redone (a
redelivered or retried job acts on each invoice once), one row's error is that row's `failed`
outcome. The services write their own audit events, attributed to the person who started the job
with `sales_bulk_job_id`. API: `POST /api/v1/o/<org>/invoices/bulk`, `GET …/bulk/<id>` (polled
by the list), `…/file` (the export's CSV built from the rows, the print's PDF joined from the
stored PDFs) and `…/results` (every row's outcome as CSV). Tests:
`backend/tests/test_sales_bulk.py` (200 invoices sent, a result per row).

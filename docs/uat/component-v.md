# UAT scripts — Component V · Accountant workspace

The practice's organisation directory, groups and tags, bulk actions, the cross-organisation
practice home and staff management. Run as UAT Practice staff (practice admin unless a step says
otherwise). Performance rows use the `seed_practice` fixture (2,000 organisations) on staging.
Data set and conventions: [UAT test scripts](index.md).

## V-01 · Organisation directory

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| V-01-AC1 | 2,000 organisations search in under 300 ms (p95) | 1. GMA seeds a scratch practice on staging: `manage.py seed_practice --orgs 2000`.<br>2. Run `make perf-directory` (k6 `tools/perf/k6/directory-search.js`) against staging and keep the summary.<br>3. Sign in as that practice's admin, open `/p/<practice>/directory` and search "maple", a BN and a province. | Seeded practice of 2,000 organisations.<br>Automated: `backend/tests/test_workspace_seed.py` | The k6 summary shows p95 < 300 ms for directory searches; on screen the results update as you type without a noticeable wait. Attach the k6 summary. | — |
| V-01-AC2 | saved view persists per user | 1. At `/p/<practice>/directory`, filter province ON and GST cycle quarterly, choose columns, sort by name; **Save view** as "ON quarterly".<br>2. Sign out and in again; open **Saved views**.<br>3. Sign in as another staff member of the practice. | Automated: `backend/tests/test_workspace_views.py` | "ON quarterly" restores the same filters, columns and sort for the first user after signing in again; the second staff member does not see it. | — |

## V-02 · Groups and tags

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| V-02-AC1 | assigning staff to a group grants access to every organisation in it and revoking removes it (A-01 sweep) | 1. At `/p/<practice>/groups`, create "Toronto office → Retail clients" and move Maple & Pine and Birch Test Org into "Retail clients".<br>2. Assign the Reviewer staff member to "Toronto office".<br>3. As the Reviewer, open both organisations from the switcher; copy a contact address.<br>4. As the admin, remove the Reviewer from the group; as the Reviewer reload the contact address. | Reviewer with no direct assignment.<br>Automated: `backend/tests/test_workspace_group_revocation_sweep.py` | With the group assignment the Reviewer reaches both organisations (the parent group's assignment covers its sub-groups); after removal the next request answers 404 and the organisations leave the switcher. | — |

## V-03 · Bulk edit and bulk actions

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| V-03-AC1 | bulk edit of 200 organisations completes in one job with per-row result and no partial silent failure | 1. In the seeded practice's directory select 200 organisations (select all on a filtered list), one of which the admin has no access to change (GMA removes it from the practice for the test).<br>2. **Bulk actions › Tags** — add tag "UAT-bulk"; **Preview changes**, then apply.<br>3. Open the job results in the progress drawer and export them. | 200 organisations; one refused.<br>Automated: `backend/tests/test_bulk_executor.py` | The preview writes nothing and shows "will change / no change / skipped" counts; one job runs; the results list every organisation with its outcome — 199 changed and the refused one named with its reason; every change is in that organisation's audit log with the job id. | — |

## V-04 · Cross-organisation dashboards

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| V-04-AC1 | every figure drills down to the organisation list that produced it | 1. Open the practice home `/p/<practice>`.<br>2. For each widget with a figure (deadlines, unreconciled bank lines, unfiled returns, trials expiring, awaiting approval, workload), note the figure and open it. | UAT Practice with Maple & Pine and Birch.<br>Automated: `backend/tests/test_dashboard_drilldown.py` | Each figure opens the directory filtered to the organisations that produced it and the list count equals the figure; a widget that fails shows its own error while the others load. | — |

## V-05 · Practice staff management

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| V-05-AC1 | dormant alert fires at 60 days | 1. GMA sets a test staff member's last sign-in to 59 days ago on staging and runs the daily dormant job; then 60 days ago and runs it again.<br>2. Open `/p/<practice>/staff` and the practice home. | Test staff member "Dormant UAT".<br>Automated: `backend/tests/test_staff_dormant.py` | No alert at 59 days; at 60 days the member is flagged dormant in the staff list, the admin gets the notification and the practice home shows the dormant-user widget. | gap-40 |
| V-05-AC2 | heatmap matches audit-log counts | 1. As the Accountant, make five changes in Maple & Pine today (e.g. edit five contacts).<br>2. As the admin open `/p/<practice>/staff/<member>` (activity heatmap), and the Maple & Pine audit log filtered to that user and today. | Automated: `backend/tests/test_staff_activity.py` | Today's heatmap cell shows the same count as the audit log's events by that user for the day (Toronto calendar day). | — |

# UAT scripts — Component A · Platform core

Tenancy, sign-in and 2FA, roles and approval limits, audit log, organisation settings and lock
dates, documents, notifications and sending domains, background jobs, search and quick-create,
design system. Data set and conventions: [UAT test scripts](index.md).

## A-01 · Practice and Organisation tenancy

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-01-AC1 | a practice member removed from an organisation receives 404 on every record of it within one request | 1. As the UAT Practice **Accountant**, open `/o/<org>/contacts` and copy the address of one contact.<br>2. As the **Practice admin**, open `/p/<practice>/staff`, open the accountant and remove the Maple & Pine assignment.<br>3. As the accountant, reload the copied contact address, then `/o/<org>/sales/invoices`. | Accountant assigned to Maple & Pine through UAT Practice; contact Lakeshore Hardware Ltd.<br>Automated: `backend/tests/test_staff_revocation_sweep.py` | The very next request shows the "We can't find that page" screen (404) for the contact and the invoices list; Maple & Pine is gone from the organisation switcher. | — |
| A-01-AC2 | a user in Org 1 requesting any Org 2 record by ID receives 404 | 1. As the Owner of Maple & Pine, create **Birch Test Org** from the organisation switcher and add a contact "Birch Customer".<br>2. Copy the contact's address (`/o/<birch>/contacts/<id>`).<br>3. Sign in as the Maple & Pine **Sales** user (no Birch membership) and open the copied address; then replace `<birch>` with Maple & Pine's id and keep the contact id. | Two organisations; Sales user member of Maple & Pine only.<br>Automated: `backend/tests/test_tenant_sweep.py` | Both addresses answer 404 ("We can't find that page"); nothing of Birch is shown, not even its name. | — |
| A-01-AC3 | the automated sweep over the router proves it for every endpoint | 1. Open the latest `main` CI run (Actions › CI › backend).<br>2. Open the `tenant_sweep` step log. | CI run on the release commit.<br>Automated: `backend/tests/test_tenant_sweep.py` | The sweep classifies every endpoint and reports 0 leaks; the job is green. Attach the run link as evidence. | — |

## A-02 · Authentication, sessions and sign-up flows

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-02-AC1 | unverified users cannot log in | 1. Open `/signup`, sign up as an organisation with a new mailbox.<br>2. Without opening the verification email, go to `/login` and sign in with the new email and password.<br>3. Open the verification link from the email, then sign in again. | New mailbox on the UAT mail catcher.<br>Automated: `backend/tests/test_auth_signup.py` | Step 2 is refused with a message asking to verify the email (no session). After verification, step 3 signs in. | — |
| A-02-AC2 | invitation links single-use | 1. As the Maple & Pine Owner, open `/o/<org>/settings/users-roles` and choose **Invite a user** with a new email and the role **Sales**.<br>2. Open the invitation email link (`/invite/<token>`), accept and set a password.<br>3. Sign out and open the same link again. | New mailbox.<br>Automated: `backend/tests/test_invitations.py` | The first opening joins Maple & Pine as Sales; the second shows that the invitation was already used (no second membership). | — |
| A-02-AC3 | an organisation owner can invite an accountant by email and the accountant lands assigned to that organisation | 1. Signed in as the Maple & Pine Owner, send the invitation through the API (the screen for it is not in this release): `POST /api/v1/invitations` with `{"kind": "organisation_accountant", "email": "<accountant email>", "role": "accountant", "organisation": "<org>"}` — GMA on call runs it from the tester's session if needed.<br>2. As the UAT Practice accountant, open the invitation email link (`/invite/<token>`); the page says the organisation invites its accountant; accept.<br>3. Open the organisation switcher and `/p/<practice>/directory`. | Accountant of UAT Practice not yet assigned to Maple & Pine.<br>Automated: `backend/tests/test_invitations.py` | After accepting, Maple & Pine appears in the accountant's organisation switcher and in the practice directory, assigned to that accountant; the invitation link cannot be used again. | — |

## A-03 · Roles and permissions (RBAC with approval limits)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-03-AC1 | parameterised test over (role × endpoint × method) | 1. Open the latest `main` CI run, backend job.<br>2. Find `tests/test_rbac_matrix.py` in the test report. | Automated: `backend/tests/test_rbac_matrix.py` | Every role × endpoint × method case passes (allowed roles get past the permission check, others get 403 / 404). Attach the run link. | gap-40 |
| A-03-AC2 | a custom role with a $5,000 bill limit cannot approve a $5,001 bill | 1. As the Owner, open `/o/<org>/settings/users-roles`, create custom role "AP clerk" from Purchasing with bill approval and set its **approval limit** for bills to 5,000.00.<br>2. Give the Purchasing tester the role.<br>3. As that tester, create a bill from Great Lakes Lumber Ltd. for 5,001.00 (tax included) at `/o/<org>/purchases/bills/new` and choose **Approve**.<br>4. Repeat with a 5,000.00 bill. | Supplier Great Lakes Lumber Ltd.; bill 5,001.00 and 5,000.00.<br>Automated: `backend/tests/test_approval_limits.py` | The 5,001.00 bill is refused with a message naming the 5,000.00 limit and stays *awaiting approval*; the 5,000.00 bill is approved. | gap-25, gap-40 |
| A-03-AC3 | an undeclared-permission endpoint fails CI | 1. Open the CI workflow (`.github/workflows/ci.yml`), backend job.<br>2. Confirm the step `python manage.py permission_check` runs on every push.<br>3. Open its log on the latest run. | Automated: `backend/tests/test_rbac_matrix.py` | The step lists every endpoint with its declared permission and ends "0 problem(s)"; a missing declaration fails the step (the command exits non-zero). | — |

## A-04 · Audit log and history

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-04-AC1 | editing an invoice amount shows old and new value | 1. Open a draft invoice for Lakeshore Hardware Ltd. at `/o/<org>/sales/invoices`, change the line price from 100.00 to 120.50 and save.<br>2. Open **History** on the invoice, then `/o/<org>/settings/audit-log`. | Draft invoice, one line at 100.00.<br>Automated: `backend/tests/test_audit_service.py` | The change is listed with *Amount: 100.00 → 120.50* (field-level diff), the user, date and time. | gap-37 |
| A-04-AC2 | UPDATE on the audit table rejected at DB level | 1. Ask GMA (on call) to run on staging, read-only session: `UPDATE audit_event SET action='x' WHERE false;` then a real `UPDATE … WHERE id = <one row>`.<br>2. Run `python manage.py audit_verify --org <org>`. | Staging database.<br>Automated: `backend/tests/test_audit_append_only.py` | The UPDATE raises an error from the database trigger (append-only); `audit_verify` reports the hash chain intact. Evidence: the console output. | — |
| A-04-AC3 | export matches on-screen rows | 1. Open `/o/<org>/settings/audit-log`; keep the default dates and filter **User** = the Owner.<br>2. Note the event count shown.<br>3. Export **CSV**, **XLSX** and **PDF**. | Last 90 days of Maple & Pine events.<br>Automated: `backend/tests/test_audit_export.py` | The default range is the last 90 days; each export holds exactly the rows on screen (same count, same order, newest first) with date, user, action, record and changes. | gap-37 |

## A-05 · Organisation settings, fiscal year and per-module lock dates

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-05-AC1 | posting dated before a module lock is refused with a message naming the lock | 1. As the Owner, open `/o/<org>/settings/lock-dates` and set the **Sales and accounts receivable** lock to 31 March 2026, level *Everyone except advisers*.<br>2. As the Sales user, approve a new invoice dated 15 March 2026.<br>3. As the practice Accountant (adviser), approve the same invoice. | Lock date 2026-03-31.<br>Automated: `backend/tests/test_orgsettings_lock_hooks.py` | Step 2 is refused: "The Sales and accounts receivable lock date is 2026-03-31 (everyone except advisers): changes dated on or before it are refused…". Step 3 succeeds (advisers pass that level). | gap-44 |
| A-05-AC2 | lock change audited | 1. Change the Sales and accounts receivable lock from 31 March to 30 April 2026.<br>2. Open `/o/<org>/settings/audit-log`, filter the record type *Lock date*. | Automated: `backend/tests/test_orgsettings_lock_dates.py` | One event per change, with the user and *date: 2026-03-31 → 2026-04-30*. | gap-44 |
| A-05-AC3 | registration-status changes always carry a user attribution | 1. Open `/o/<org>/settings/registrations`, edit the GST/HST registration (e.g. change the filing frequency note or effective date) and save.<br>2. Open the registration's history and the audit log. | GST/HST registration 680342474RT0001.<br>Automated: `backend/tests/test_orgsettings_attribution.py` | Every change shows who made it (a person, or "System: <job>" for automatic changes) — never an unattributed change. | gap-44 |

## A-06 · File storage and documents inbox

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-06-AC1 | file from Org 1 unreachable from Org 2 | 1. In Maple & Pine, upload a PDF at `/o/<org>/documents` and copy its preview / download address.<br>2. Sign in as a user of Birch Test Org only and open the copied address. | Any PDF.<br>Automated: `backend/tests/test_files_isolation.py` | 404 for the Birch user; the signed download address also expires after 5 minutes. | — |
| A-06-AC2 | 25 MB limit | 1. At `/o/<org>/documents`, upload a 24 MB PDF, then a 26 MB PDF. | Two generated PDFs (24 MB, 26 MB).<br>Automated: `backend/tests/test_files_upload.py` | The 24 MB file is accepted; the 26 MB file is refused before upload with the 25 MB limit named. | — |
| A-06-AC3 | MIME validated | 1. Rename a Windows `.exe` to `invoice.pdf` and upload it at `/o/<org>/documents`.<br>2. Upload a real PDF. | Renamed executable.<br>Automated: `backend/tests/test_files_upload.py` | The renamed file is refused ("isn't a PDF…"); the real PDF is accepted. | — |
| A-06-AC4 | inbound email lands in the right organisation's inbox within 60 s | 1. At `/o/<org>/documents` choose **Copy address** (the organisation's inbound address).<br>2. From the tester's mailbox send an email with a PDF attachment to that address; note the time.<br>3. Watch the **Inbox** tab of Maple & Pine and of Birch Test Org. | Inbound address docs+…@in.<domain> of Maple & Pine.<br>Automated: `backend/tests/test_files_inbound_email.py` | The PDF appears in Maple & Pine's Inbox within 60 seconds (source *email*, sender shown, unknown senders flagged) and never in Birch's. | gap-32 |

## A-07 · Notifications, email and custom sending domain

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-07-AC1 | email from a verified organisation domain passes DMARC in the test harness | 1. Open `/o/<org>/settings/email-domain`, add the UAT test domain and publish the SPF, DKIM, DMARC and return-path records shown.<br>2. Choose **Verify now** (it also checks every 20 seconds while the page is open) until every record is verified.<br>3. Send an invoice email (`/o/<org>/sales/invoices/<id>/email`) to the harness mailbox and open the received message headers. | UAT test domain controlled by GMA; harness mailbox.<br>Automated: `backend/tests/test_notifications_dmarc.py` | The page says "Verified: your emails now go from …"; the received message's Authentication-Results shows `dmarc=pass` for the organisation's domain. | gap-42 |
| A-07-AC2 | bounced addresses flagged on the contact | 1. Set the email of contact Niagara Patio Supply Co. to the provider's bounce test address.<br>2. Email it an invoice.<br>3. Open the contact. | Provider bounce address.<br>Automated: `backend/tests/test_notifications_bounces.py` | After the provider's bounce webhook, the contact's email shows a *bounced* flag and later sends warn about it. | — |

## A-08 · Background jobs and scheduling

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-08-AC1 | failed job retried with backoff and visible | 1. As Platform owner, open `/console/jobs`.<br>2. Filter **Failed**; open a failed job (GMA triggers one on staging with the failing test job if none exists).<br>3. Read its attempts, then choose **Retry**. | Automated: `backend/tests/test_job_retry.py` | The job shows each attempt with growing delays (exponential backoff) and its error; after the retry its status and attempt count update in the list. | — |
| A-08-AC2 | two workers cannot run the same schedule tick twice | 1. Open the CI backend run and find `tests/test_job_beat.py` and `tests/test_job_worker_restart.py`.<br>2. On staging, with two workers running, open `/console/jobs` and filter a scheduled job (e.g. recurring invoices) for one tick. | Automated: `backend/tests/test_job_beat.py` | Exactly one run per schedule tick is listed; the CI tests (two beats → one execution; worker killed mid-task → job completes once) pass. | — |

## A-09 · Global search and quick-create

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-09-AC1 | searching a journal narration returns the journal | 1. Post a manual journal at `/o/<org>/accounting/journals/new` with narration "UAT accrual Lakeshore".<br>2. Press **Ctrl+K** (⌘K) and type `accrual Lakeshore`. | Journal narration "UAT accrual Lakeshore".<br>Automated: `backend/tests/test_search_providers.py` | The journal is listed under journals; choosing it opens the journal. | gap-52 |
| A-09-AC2 | searching "lock date" opens the settings page | 1. Press **Ctrl+K**, type `lock date`.<br>2. Choose the first result. | Automated: `backend/tests/test_search_static.py` | *Lock dates* (settings) is offered; choosing it opens `/o/<org>/settings/lock-dates`. The French synonym "date de verrouillage" finds it too. | gap-52 |
| A-09-AC3 | every quick-create has a shortcut documented in the UI | 1. Press **?** in Maple & Pine to open the shortcut sheet.<br>2. Open the **+ New** menu and the command palette.<br>3. Try `N I`, `N B`, `N C`. | Owner account (all products). | The sheet lists every quick-create with its keys (N I invoice, N B bill, N C contact, quote, purchase order, journal, spend / receive money, transfer, bank account, loan, pay run, invite a user); the menu shows the same keys and `N I` opens a new invoice. | gap-52 |

## A-10 · Single design system and localisation baseline

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| A-10-AC1 | visual regression suite passes on every list/editor | 1. Open the latest `main` CI run, job *e2e* / visual.<br>2. Open the visual regression report. | Automated: `frontend/e2e/visual.spec.ts` | Every list and editor screenshot matches its baseline (0 unexpected differences). Attach the run link. | gap-01 |
| A-10-AC2 | a lint rule rejects hard-coded strings not in the i18n catalogue | 1. Open the CI frontend job log, step `lint:i18n`.<br>2. Open `frontend/eslint.i18n.config.mjs`. | Automated: `frontend/src/i18n/lint.test.ts` | The rule `formatjs/no-literal-string-in-jsx` runs with zero warnings allowed; the lint test proves a literal string fails it. | gap-38 |
| A-10-AC3 | the invoice, bill, PO and quote editors share one grid component | 1. Open a new invoice, bill, purchase order and quote (`N I`, `N B`, PO and quote from **+ New**).<br>2. Compare the line grid: columns, column chooser, keyboard navigation, totals. | Owner account. | The four editors show the same line grid (item, description, qty, price, discount, account, tax code, tax amount, amount; column chooser; same keyboard behaviour); only the side-specific accounts and tax codes differ. | gap-01, gap-24 |

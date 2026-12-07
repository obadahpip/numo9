# UAT scripts — Component D · Sales

The shared document grid, quotes, invoices and posting, **invoice revisions (101 → 101-1)**,
recurring invoices, payments received, credit notes, reminders and statements, the sales
overview and the invoice pay link. User guides: `docs/user-guide/quotes.md`, `invoices.md`,
`revising-invoices.md`, `recurring-invoices.md`, `receiving-payments.md`, `credit-notes.md`,
`invoice-reminders-and-statements.md`, `sales-overview-and-invoice-list.md`. Data set and
conventions: [UAT test scripts](index.md).

## D-01 · Sales document grid (shared)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-01-AC1 | purchase tax codes and expense accounts are not offered on a sales line | 1. Open a new invoice (`N I`, `/o/<org>/sales/invoices/new`) for Lakeshore Hardware Ltd.<br>2. Open the line's **Account** picker and type "6080"; open the **Tax code** picker. | Automated: `backend/tests/test_documents_validation.py` | The account picker offers revenue and other-income accounts only (no 6080 Office supplies); the tax picker offers sales codes only (no purchase / ITC codes). Sending a purchase code through the API is refused by the side validator. | gap-07 |
| D-01-AC2 | an expired rate cannot be selected | 1. On a new invoice dated today for Red River Renovations (MB), open the tax picker and search "RST".<br>2. Change the invoice date to 15 June 2019 and search again. | Code "GST 5 % + RST 8 % (Manitoba) on sales" ended 30 June 2019; "GST 5 % + RST 7 %" from 1 July 2019.<br>Automated: `backend/tests/test_documents_validation.py` | Dated today, only "GST 5 % + RST 7 % (Manitoba) on sales" is offered — the 8 % version is hidden and refused on save by the effective-date check; dated 15 June 2019 the 8 % version is the one offered. | gap-08 |
| D-01-AC3 | totals match a reference sheet for 50 fixture documents | 1. Open the CI run of `tests/test_documents_calculator.py` and `tests/test_invoice_fixtures.py`.<br>2. On staging, enter three of the reference documents by hand (ON HST, QC GST + QST, BC GST + PST with a line discount and a document discount) and compare the totals. | Reference sheet in `tests/test_invoice_fixtures.py` (50 documents, every province).<br>Automated: `backend/tests/test_invoice_fixtures.py` | The 50 fixtures match the reference sheet to the cent in CI; the three hand-entered invoices show the same subtotal, tax per component and total as the sheet. | gap-10 |

## D-02 · Quotes

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-02-AC1 | accepted quote converts with identical lines | 1. At `/o/<org>/sales/quotes/new` create a quote for Rideau Home & Garden Inc. with two lines, one optional line and a 20 % deposit request; send it.<br>2. Open the public link (`/q/<token>`) from the email, tick the optional line, type a name, sign and accept.<br>3. Back in the quote choose **Convert to invoice**. | Quote with optional line and deposit.<br>Automated: `backend/tests/test_quote_convert.py` | The quote shows *Accepted* with the acceptance evidence (name, signature, time); the draft invoice has the same counted lines (item, description, quantity, price, discount, account, tax) including the chosen option. | gap-17 |
| D-02-AC2 | expired quote cannot be accepted | 1. Create a quote expiring yesterday (or let the expiry job pass midnight).<br>2. Open its public link and try to accept.<br>3. Look at the quote in the list, in its tab and on the overview. | Automated: `backend/tests/test_quote_expiry.py` | The public page says the quote has expired and offers no acceptance; it shows *Expired* consistently in the list, the tab and the overview. | gap-05, gap-17 |

## D-03a · Invoices and posting

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-03a-AC1 | approving posts a balanced JE | 1. Create invoice for Lakeshore Hardware Ltd.: 1 × 1,000.00 on 4000 Sales, HST 13 %.<br>2. Choose **Approve**; open the invoice's journal (posting) and `/o/<org>/reports/general-ledger`. | Invoice total 1,130.00.<br>Automated: `backend/tests/test_invoice_approve.py` | One journal: Dr 1100 Accounts receivable 1,130.00 / Cr 4000 Sales 1,000.00 / Cr 2100 GST/HST payable 130.00 — balanced, numbered, linked to the invoice. | — |
| D-03a-AC2 | PDF matches fixture | 1. Download the PDF of the approved invoice.<br>2. Check page size, margins, issuer block (GST/HST registration), customer, lines, tax per component and totals. | Automated: `backend/tests/test_invoice_pdf.py` | A Letter page with 1 in margins, the Numo9 template, the GST/HST program account, Canadian date and currency format, totals equal to the invoice. | gap-43 |

## D-03b · Invoice revisions (editable posted invoices)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-03b-AC1 | editing invoice 101 (CAD 1,130.00) to CAD 1,017.00 produces 101-1 | 1. Approve invoice 101 to Lakeshore Hardware Ltd.: 1 × 1,000.00, HST 13 % (1,130.00) — use the invoice number the org gives if 101 is taken and read "101" as that number below.<br>2. Choose **Edit**: the notice says editing creates revision 101-1.<br>3. Change the price to 900.00, reason **Price correction**, **Save revision**; read the confirmation (AR −113.00 · GST/HST −13.00 · reverses / posts) and choose **Save revision 101-1**. | Invoice 101, 1,130.00 → 1,017.00.<br>Automated: `backend/tests/test_invoice_revision_golden.py` | The invoice now shows **Invoice 101-1** with the purple **Revised** badge, total 1,017.00; without a reason nothing is saved. | — |
| D-03b-AC2 | AR for the contact changes by exactly −113.00 | 1. Before step 3 of D-03b-AC1, note Lakeshore's balance on `/o/<org>/reports/aged-receivables-summary`.<br>2. After saving the revision, run the report again. | Automated: `backend/tests/test_invoice_revision_golden.py` | Lakeshore's AR is exactly 113.00 lower; AR control account = sum of open current revisions. | — |
| D-03b-AC3 | the GL has two linked JEs (reversal + repost) | 1. Open invoice 101-1's history / postings.<br>2. Open `/o/<org>/reports/journal-report` for the day. | Automated: `backend/tests/test_invoice_revision_posting.py` | Two journals linked to the revision: the reversal of 101's journal (on 101's date) and the posting of 101-1 (1,017.00), both pointing to the revision. | — |
| D-03b-AC4 | the tax report for the period reflects 1,017.00 only | 1. Run `/o/<org>/reports/tax-summary` and `/o/<org>/reports/tax-detail` for the invoice's period. | Automated: `backend/tests/test_invoice_revision_golden.py` | The invoice appears once, as 101-1: sales 900.00, HST 117.00 (total 1,017.00); 101's 1,130.00 is not counted. | gap-54 |
| D-03b-AC5 | 101 remains viewable and marked superseded | 1. On invoice 101-1, open the revision history and choose revision 101 (or use the left arrow key).<br>2. Download that version's PDF; open the customer link (`/i/<token>`). | Automated: `backend/tests/test_invoice_revision_pdf.py` | 101 is shown read-only as issued, with the date it was replaced; its PDF is watermarked *Superseded*; the 101-1 PDF says "Revision 1 of invoice 101, supersedes version issued on …"; the customer link shows 101-1. | — |
| D-03b-AC6 | a 1,000-run property test over random edits never leaves AR ≠ sum of open current revisions | 1. Open the CI run of `tests/test_invoice_revision_property.py` (and the concurrency test).<br>2. On staging, two testers open the same invoice and save a revision at the same time. | Automated: `backend/tests/test_invoice_revision_property.py` | The property test passes; of the two simultaneous saves one is saved and the other gets a conflict asking to reload (no lost update). | — |

## D-04 · Recurring invoices

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-04-AC1 | exactly one invoice per tick after worker restart | 1. At `/o/<org>/sales/recurring-invoices/new` create a monthly recurring invoice for Huron Builders Co-operative (same grid; placeholder `{Month}` in the description; create as draft) starting today.<br>2. GMA restarts the worker during the tick on staging (`tests/test_job_worker_restart.py` covers the kill).<br>3. Open `/o/<org>/sales/invoices` filtered by the contact. | Automated: `backend/tests/test_recurring_invoice_generation.py` | Exactly one invoice for the occurrence, with the placeholder filled; the schedule's next date moved once. | gap-13 |

## D-05 · Payments received and allocation

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-05-AC1 | AR decreases by exactly the payment | 1. Note Niagara Patio Supply Co.'s AR.<br>2. At `/o/<org>/sales/payments/new` record 1,500.00 received into RBC Business Chequing, allocated to two open invoices (one fully, one partly).<br>3. Run the AR aging again and open the invoices. | Two open invoices.<br>Automated: `backend/tests/test_payment_posting.py` | AR is exactly 1,500.00 lower; one invoice *Paid*, the other *Partially paid* with the right balance; an overpayment would become customer credit. | — |

## D-06 · Credit notes

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-06-AC1 | applying reduces balance and posts reversal of revenue/tax | 1. From an approved invoice choose credit (or open `/o/<org>/sales/credit-notes/new`): credit 200.00 + HST for Lakeshore Hardware Ltd.; approve.<br>2. Apply it to the invoice.<br>3. Open the credit note's posting and the invoice balance. | Automated: `backend/tests/test_credit_note_posting.py` | The credit note opens as a full page (no redirect); approving posts Dr 4000 Sales 200.00, Dr 2100 GST/HST payable 26.00, Cr 1100 AR 226.00; applying reduces the invoice balance by 226.00. | gap-14 |

## D-07 · Reminders and statements

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-07-AC1 | no reminder for paid or disputed invoices | 1. At `/o/<org>/sales/reminders` set a schedule: 3 days before due, on due, 7 days after.<br>2. Have three overdue invoices: one paid, one marked with **Mark as disputed**, one open.<br>3. Let the reminder run (GMA advances the run on staging) and open the mail catcher. | Automated: `backend/tests/test_reminder_eligibility.py` | Only the open invoice gets a reminder; the paid and disputed ones are skipped (the run lists why). | gap-16 |
| D-07-AC2 | before-due reminder sent on schedule | 1. With the schedule above, an invoice due in 3 days.<br>2. Check the mail catcher on its reminder day, in the sending window. | Automated: `backend/tests/test_reminder_runs.py` | The before-due reminder goes out on that day, inside the sending window, exactly once; escalation, opt-out per contact and the late-fee option are available on the schedule. | gap-16 |

## D-08 · Online invoice pay link

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-08-AC1 | "Pay now" button in invoice/reminder/statement emails; link + QR on PDF; included only when the online-payments gateway is active and the invoice approved (phase plan D-08) | 1. With Stripe test mode connected (`/o/<org>/settings/payments`), approve and email an invoice.<br>2. Open the email in the mail catcher and the invoice PDF.<br>3. Repeat with a draft invoice and with payments disconnected. | Stripe test mode.<br>Steps follow the phase plan: D-08 was not on `main` when the scripts were written. | The email has a **Pay now** button and the PDF the pay link with a QR code; no link for a draft or without the gateway. | — |
| D-08-AC2 | the link is never regenerated on revision: superseded PDFs keep the same chain link, which resolves to the current revision (phase plan D-08, P-02) | 1. Revise the emailed invoice (D-03b) to 101-1.<br>2. Open the pay link from the first email. | Automated: `backend/tests/test_payments_paylink_resolver.py` | The old link opens the pay page of 101-1 (current balance), never the superseded amount. | — |

## D-09 · Sales overview and lists

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| D-09-AC1 | overview counts equal list counts for every tile | 1. Open the sales overview `/o/<org>/sales`.<br>2. For each tile (Draft, Awaiting approval, Awaiting payment, Overdue, Paid, Credit notes…), note the count and open it. | Automated: `backend/tests/test_sales_overview.py` | Each tile opens the invoices list on its tab and the list count equals the tile; Overdue and Credit notes tabs exist; saved filters, column chooser and the revision badge are on the list. | gap-05, gap-06, gap-22 |

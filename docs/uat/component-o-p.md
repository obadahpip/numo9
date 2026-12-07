# UAT scripts — Components O and P · Practice management and client portal, Online payments

The free Practice set — service catalogue, engagements, document requests, deadline calendar,
client portal, staff task board (O) — and online payments: the Stripe connection, invoice pay
link, pay-per-service checkout, PAD mandates, refunds and disputes, the tax-payment provider
adapter (P). The Plan's O and P cards are grouped "as v1.0": its own criteria are O-01-AC1
(keyed by the first ID), P-01-AC1 and P-06-AC1/AC2; the other rows quote the Phase 4 plan cards.

**Status when these scripts were written:** O-01, O-02, P-01, P-02 and P-06 are on `main`;
O-03 … O-06 and P-03 … P-05 were being completed on other branches. The steps of those rows
follow the phase plan's wording (screens, labels and paths may differ slightly once merged —
the tester follows the deliverable's user guide where the screen names differ) and their CI
evidence is attached once their test files exist. User guides on `main`:
`docs/user-guide/practice-services.md`, `practice-engagements.md`, `accept-online-payments.md`,
`get-paid-online.md`, `pay-your-taxes.md`; `docs/payments/tax-payment-providers.md`. Data set
and conventions: [UAT test scripts](index.md).

## O-01 · Service catalogue (grouped card O-01 … O-06)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| O-01-AC1 | a cycle switch in G-03a updates the calendar within one job cycle | 1. Open the practice deadline calendar (O-04) and note Maple & Pine's next GST/HST deadlines (quarterly).<br>2. Switch Maple & Pine's GST/HST to monthly effective next month (G-03a-AC1 steps).<br>3. Wait one job cycle (the deadline regeneration job; GMA can trigger it) and reload the calendar. | Steps follow the plan (O-04 on another branch); the G-03a side: `backend/tests/test_filing_regenerate.py`. | The quarterly deadline after the switch date is gone and the monthly deadlines appear with their due dates within one job cycle; filed periods' deadlines are unchanged; no duplicate deadline (natural key org:type:registration:period). | — |
| O-01-AC2 | services priced in CAD with a sales tax code effective today; effective-dated price changes never rewrite past engagements; archived services can't be bought but stay on historical engagements (phase plan O-01) | 1. At `/p/<practice>/services` create "Year-end financial statements" 2,400.00 + HST, portal-visible; add a price of 2,600.00 effective next month.<br>2. Archive an old service used by an engagement; try to delete it. | Automated: `backend/tests/test_practice_services_acceptance.py` | The price on each date is the effective one (2,400.00 today, 2,600.00 from next month); a purchase tax code is refused; deleting the used service is refused and archiving is offered; past engagements keep their price. | — |

## O-02 · Engagements

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| O-02-AC1 | engagements follow proposed → awaiting signature → engaged → in progress → in review → completed → billed (audited with actor and reason); the letter is signed with evidence by the organisation's owner; billing creates the invoice in the practice's books (phase plan O-02) | 1. At `/p/<practice>/engagements` create an engagement for Maple & Pine with the year-end service; generate the letter and **send for signature**.<br>2. As the Maple & Pine Owner sign it (click-to-sign); as the Sales user try to sign.<br>3. Move it through to completed and bill it. | Automated: `backend/tests/test_practice_engagements_acceptance.py` | Disallowed transitions are refused; only the Owner can sign (evidence: signer, time, IP, document hash) and the signed letter can't change; each transition is in the history; billing creates the practice-side invoice at the service price on the engagement date. | — |

## O-03 · Document requests

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| O-03-AC1 | checklists of documents from templates with per-item due dates, required / optional, "not applicable" with reason, reminders 2/5/10 days; uploads land only in the requesting organisation's Documents inbox tagged by period / tax year; only practice staff accept items; the request closes when every required item is accepted or N/A (phase plan O-03) | 1. As the Accountant, send Maple & Pine a "Year-end" request (bank statements, T4 summary, loan statement — one optional).<br>2. As the Owner, in the portal upload two files, mark the optional item N/A with a reason, upload one wrong file and replace it.<br>3. As the Accountant accept two items, reject one with a comment; then accept the replacement. | Steps follow the plan (O-03 on another branch). | Files land in Maple & Pine's Documents inbox tagged with the period / tax year (never elsewhere; 25 MB and MIME limits apply; a duplicate warns); the owner can't accept items; completion % moves; the request closes when all required items are accepted or N/A and the reminders stop. | gap-32, gap-51 |

## O-04 · Deadline calendar

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| O-04-AC1 | deadlines from each organisation's filing cycles and remittance types, due at 23:59 organisation-local time, rolled to the next business day; statuses upcoming / due soon / overdue / filed / paid (paid from G-09); filters by organisation, group, staff and type (phase plan O-04) | 1. Open the practice deadline calendar; filter Maple & Pine, then the staff member, then type *payroll remittance*.<br>2. Pay a GST/HST period through G-09 (G-09-AC1) and reload.<br>3. Stop Birch's filing (G-03b-AC1) and reload. | Steps follow the plan (O-04 on another branch); the G-09 side: `backend/tests/test_taxpayments_downstream.py`. | Deadlines show their status and due date (weekend / holiday rolled forward); the paid period shows *paid*; no deadline after Birch's stop; an organisation removed from the practice disappears from staff calendars at once. | — |

## O-05 · Client portal

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| O-05-AC1 | portal users see only their organisation; home "What needs you" with one click to act; the current invoice revision shown with a badge and links to superseded versions; subscription / package and tax-payments views; practice staff "view as client" read-only and audited (phase plan O-05) | 1. As the Maple & Pine Owner open the portal: home, invoices (open 101-1 from D-03b), subscription and package, tax payments.<br>2. As the Accountant choose "view as client" and try to change something.<br>3. Sign in as a user of two organisations and switch. | Steps follow the plan (O-05 on another branch). | Only Maple & Pine's data; 101-1 shows the *Revised* badge with a link to 101; the package and tax payments are visible; view-as-client is read-only and listed in the audit log; read-only / grace states show a banner, not a block. | gap-41 |

## O-06 · Staff task board

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| O-06-AC1 | board To do / Doing / Waiting on client / Done with filters by staff and organisation / group; tasks generated once per source (engagement, deadline, request); bulk reassign; an assignee who loses access is flagged "needs reassignment" (phase plan O-06) | 1. Open the practice task board after O-02 / O-03 / O-04 created tasks; move one to Doing; bulk reassign two to the Reviewer.<br>2. Remove the Reviewer's access to Maple & Pine. | Steps follow the plan (O-06 on another branch). | Generated tasks exist once each and link to their source; the workload per staff updates the practice home (V-04); the Reviewer's Maple & Pine tasks are flagged "needs reassignment". | — |

## P-01 · Stripe connection

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| P-01-AC1 | test-mode checkout end to end on both | 1. Organisation side: at `/o/<org>/settings/payments` connect Stripe in **test mode** (Connect onboarding); the status card shows the account and the mapped Stripe Clearing / fees accounts.<br>2. Pay an invoice with card 4242 4242 4242 4242 from its pay link (P-02-AC1).<br>3. Practice side: at `/p/<practice>/settings/payments` connect the practice's own test account; platform side: subscribe Birch with a test card (U-04). | Stripe test mode, test cards.<br>Automated: `backend/tests/test_payments_harness.py` | Both connections show *test mode* and healthy; the invoice payment and the subscription complete end to end; the payout journal (Dr bank / Dr fees / Cr Stripe Clearing) posts when the test payout is paid; Stripe Clearing reconciles to the Stripe balance. | — |

## P-02 · Invoice payment

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| P-02-AC1 | the pay link follows the current invoice revision; paying a superseded revision's link redirects to the current one (Plan P-02); on success a payment is allocated to the current revision (Dr Stripe Clearing / Cr AR) with a receipt (phase plan P-02) | 1. Open invoice 101's pay link (`/pay/<token>`) and pay part of it with a test card (if partial payments are on), then revise the invoice (D-03b) and open the old link again.<br>2. Revise an invoice while a payer has the page open, then confirm.<br>3. Pay a USD invoice. | Stripe test mode.<br>Automated: `backend/tests/test_payments_paylink_resolver.py` | The old link lands on 101-1 with a banner and its current balance; a revision during checkout refreshes the page with no charge; the payment posts Dr Stripe Clearing / Cr AR once (webhook and confirmation idempotent) and the receipt goes out in the contact's language; the USD invoice is charged in USD with the FX difference realised. | gap-11 |

## P-03 · Pay-per-service checkout

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| P-03-AC1 | portal shop of portal-visible services with Stripe Checkout on the practice's account; one fulfilment per session: practice-side invoice + payment, organisation-side bill marked paid, engagement created, receipt; price snapshot at session creation (phase plan P-03) | 1. As the Maple & Pine Owner open the portal shop, buy "Year-end financial statements" with a test card.<br>2. Change the service price while a second checkout is open, then complete it.<br>3. Replay the checkout webhook. | Steps follow the plan (P-03 on another branch). | Practice books: invoice + payment; Maple & Pine: a paid bill from the practice contact; an engagement created; tax by place of supply; the second checkout uses the price at its creation; the replay creates nothing more; a practice not on Connect shows "Contact your accountant to buy". | — |

## P-04 · PAD mandates and recurring billing

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| P-04-AC1 | the customer authorises PAD once on a mandate page; recurring invoices with auto-collect charge the mandate for the current revision balance through the P-02 posting path; one attempt per revision per day, retries then notify; revoked mandate turns auto-collect off (phase plan P-04) | 1. Send Huron Builders Co-operative the mandate page; authorise PAD with Stripe's Canadian test bank account.<br>2. Turn on auto-collect on its recurring invoice; let the tick run; then use the failing test account and let the retries run.<br>3. Revoke the mandate from Stripe's test dashboard. | Steps follow the plan (P-04 on another branch). | Numo9 stores only the mandate id, status and bank display; the invoice is charged once, shown "payment pending" until it succeeds (AR reduced only then); failures retry 2 × 3 days apart then notify; revocation turns auto-collect off with a notice. | — |

## P-05 · Refunds and disputes

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| P-05-AC1 | refunds ≤ captured − already refunded post the reversal (Cr Stripe Clearing / Dr AR or customer credit) within the user's A-03 limit; disputes tracked with deadline and evidence; lost → reversal + fee, won → reinstated (phase plan P-05) | 1. Refund 50.00 of an online payment, then try to refund more than what remains.<br>2. Trigger a test dispute (Stripe test card for disputes), upload the invoice PDF and revision history as evidence; let it close as lost; repeat with won.<br>3. Refund a payment dated in a locked period. | Steps follow the plan (P-05 on another branch). | The over-refund is refused; the refund posts its reversal and is audited; a user over their refund limit is refused; the lost dispute posts the reversal and the dispute fee, the won one reinstates; the locked-period refund posts in the open period with a reference. | — |

## P-06 · Tax-payment provider adapter

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| P-06-AC1 | swapping providers changes no screen in G-09 | 1. At `/o/<org>/settings/tax-payment-route` switch between the test provider and the bank bulk bill-payment file provider (and the assisted route).<br>2. Open `/o/<org>/tax/payments` and a payment review after each switch.<br>3. Open the CI log of `lint-imports` (contract "Tax payments import only numo9.taxproviders.interface"). | Automated: `backend/tests/test_taxproviders_import_contract.py` | The tax payments screens are the same whatever the provider (only the "How this payment is sent" text names the route); the import contract passes — G-09 reaches providers only through the interface. | — |
| P-06-AC2 | stub provider drives the full state machine in CI | 1. Open the CI run of `tests/test_taxproviders_contract.py` and `tests/test_taxproviders_stub.py`.<br>2. On staging use the sandbox controls (force Confirmed, Failed, Pending) on three payments. | Automated: `backend/tests/test_taxproviders_contract.py` | Every provider passes the contract (idempotency, statuses, cancel); the stub drives quoted → initiated → submitted → confirmed / failed / cancelled; the staging payments follow the forced outcomes. | — |

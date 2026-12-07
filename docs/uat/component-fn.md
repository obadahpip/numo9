# UAT scripts — Finance · FN-01 … FN-05

Loans and credit terms (Phase 2, v2.1 deliverables): the loan register, payment calculator and
amortisation schedule, automatic loan posting, credit-terms interest and the finance reports and
KPIs. The Plan's §3 has no Finance card: every row quotes the acceptance of the Phase 2 plan's
deliverable card. User guides: `docs/user-guide/loans.md`, `loan-schedules.md`,
`loan-postings.md`, `credit-terms.md`, `finance-reports.md`. Data set and conventions:
[UAT test scripts](index.md).

## FN-01 · Loan register

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| FN-01-AC1 | a loan creates (or links) its liability account and the disbursement posts once (Dr bank / Cr loan liability, or linked to an existing entry — no double posting); terms editable only in draft (phase plan FN-01) | 1. **Finance → Loans → Add loan** (`/o/<org>/finance/loans/new`, or **Alt+Shift+L**): vehicle loan, **We borrowed**, lender Northern Insurance Brokers Inc. as placeholder lender, principal 35,000.00, 6.49 % monthly compounding, 60 monthly payments, first payment next month; preview and confirm the ledger accounts.<br>2. Activate with the disbursement to RBC Business Chequing.<br>3. Try to edit the rate on the active loan. | Automated: `backend/tests/test_finance_acceptance.py` | A long-term debt sub-account (GIFI 3140) is created under the loans parent; the disbursement posts Dr chequing 35,000.00 / Cr the loan account once; the rate is read-only once active (changes go through a rate change event). | — |

## FN-02 · Payment calculator and amortisation schedule

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| FN-02-AC1 | the schedule matches the reference calculator to the cent (0.00 on the payment, ≤ 0.01 on the final adjustment); every recalculation creates a new schedule version with its reason (phase plan FN-02) | 1. Open the loan's **Schedule** tab; note the payment and the last line.<br>2. Compare with the reference fixture of the same terms (`tests/fixtures/finance/loans/`) or the client-chosen calculator.<br>3. Record a rate change to 5.99 % from month 13 and open the schedule versions and their diff; download the schedule PDF. | Automated: `backend/tests/test_finance_schedule_crosscheck.py` | The payment equals the reference to the cent and the final balance is 0.00 (last payment adjusted ≤ 0.01); the rate change creates version 2 with its reason and a diff of the payments that moved; posted lines are unchanged. | — |

## FN-03 · Automatic loan posting

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| FN-03-AC1 | each scheduled payment posts once (Dr loan principal + Dr interest / Cr bank, type loan_payment, linked to its schedule line); the loan liability in the GL equals the schedule's closing balance; a payment in a locked period is held, never moved (phase plan FN-03) | 1. With auto-post on, let the daily job run on the first payment date (GMA runs it on staging; twice).<br>2. Open the loan's **Postings** tab, the journal and the loan account on the trial balance.<br>3. Lock the GL to the next payment date (`/o/<org>/settings/lock-dates`) and run the job on it. | Automated: `backend/tests/test_finance_loan_posting.py` | One journal per schedule line (the second run posts nothing); principal and interest split as the schedule line; the GL loan balance equals the schedule's closing balance; the locked-period payment is held with the lock named. | — |

## FN-04 · Credit-terms interest handling

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| FN-04-AC1 | overdue interest charged by an interest-charge invoice (Dr AR / Cr interest income), none on disputed invoices or opted-out contacts; an E-07 discount is never re-posted (phase plan FN-04) | 1. At `/o/<org>/settings/payment-terms` add late interest 2 % per month, 10 grace days, minimum 5.00 to Net 30; give it to Sudbury Paint & Décor.<br>2. With a 1,000.00 invoice 40 days overdue and one disputed, open `/o/<org>/finance/credit-terms/interest-run`, preview, create.<br>3. Open the interest-charge invoice and its journal. | Automated: `backend/tests/test_finance_credit_terms_fixtures.py` | One interest-charge invoice for the open overdue invoice only (none for the disputed one), with the "Exempt" default tax code, posting Dr AR / Cr interest income; the run matches the fixture amounts; early-payment discounts already posted by E-07 are only reported. | — |

## FN-05 · Loan and interest reports and finance KPIs

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| FN-05-AC1 | the finance reports tie to the GL in both books: loan continuity closing = GL liability, interest = GL interest accounts, current portion = principal due within 12 months (phase plan FN-05) | 1. Open **Reports › Finance** (`/o/<org>/reports`): Loan continuity, Interest by loan and period, Loan schedule summary (12-month cash requirement), Credit terms, Shareholder loans; switch the book between Accounting, Tax and Side by side.<br>2. Compare with the trial balance per book and the loan's schedule. | Automated: `backend/tests/test_finance_reports_acceptance.py` | Continuity closing equals the loan liability per book; interest equals the GL interest accounts; the current portion equals the principal of lines due in the next 12 months; finance KPIs evaluate through the formula registry. | — |

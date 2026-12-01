# ADR-0010: Loan engine — rate conventions, rounding, schedule versions and the posting model

| | |
|---|---|
| **Status** | proposed — becomes accepted when the FN-01 pull request is merged |
| **Date** | 2026-11-30 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | FN-01-T01 (the phase plan calls it "ADR-007"; repository numbering is sequential and ADR-0007 is already the bank-accounts decision, so it is ADR-0010). Used by FN-02 (schedule), FN-03 (posting), FN-04 (credit-terms interest) and FN-05 (reports). |

## Context and problem statement

The Finance module (phase plan §6.3, FN-01…FN-05, Quotation §4 ★) records every loan of an
organisation, splits each payment into principal and interest and posts it. Loan maths is full of
silent conventions: a "6.99 %" rate can be nominal or effective, compounded monthly or
semi-annually (Canadian mortgages, *Interest Act* s. 6), paid weekly or monthly; rounding can be
per line or at the end; a rate change can bite from its day or from the next payment. If each
deliverable picks its own convention the schedule will not match the lender's letter to the cent,
and a recalculation can silently rewrite interest that was already posted. Xero has no loan module
(xero_teardown), so there is no behaviour to stay compatible with; Canadian lender practice and
the client's calculator are the reference. This ADR fixes the conventions **before** FN-01 stores
the terms, so the `Loan` record carries exactly the inputs the engine needs.

## Decision drivers

1. **Match the lender to the cent** — the payment on the lender's letter (car loan 35,000 at
   6.99 % for 60 months → 692.88) must come out of the engine with tolerance 0.00.
2. **Explicit, never implied** — every convention that changes a number is a stored field of the
   loan, shown in "More terms", with a default.
3. **The past never moves** — posted schedule lines are immutable; recalculations only change the
   future.
4. **One posting path** — loan entries go through the posting engine (C-02 `post_journal()`,
   ADR-0003), never around it, and a disbursement is never posted twice.
5. **Deterministic and testable** — pure `Decimal` maths with a fixed context, no floats, so the
   Python engine and its TypeScript preview port (FN-02-T13) agree byte for byte.

## Considered options

1. **Stored conventions + effective periodic rate + per-line cent rounding + versioned schedules
   with an immutable posted prefix** — chosen.
2. A single "APR" field and float maths (numpy-financial) at run time.
3. Recompute the whole schedule on every change and post adjusting entries for the differences.

## Decision outcome

**Chosen option:** option 1, because it is the only one that meets drivers 1–5 together.

### 1. Rate conventions

- The loan stores the **nominal annual rate** as a percentage (`Loan.nominal_annual_rate`,
  4 decimals: `6.9900` = 6.99 %), never an effective rate or an APR. Forms accept `6.99`,
  `6.99%` or `0.0699` (phase plan §3.1 rule 7) and always store the percentage. The engine
  (`numo9.finance.schedule`, FN-02) works with the **fraction** `j = nominal_annual_rate / 100`
  (`Decimal("0.0699")`, `Loan.annual_rate_fraction`).
- **Compounding frequency** `m` (`Loan.compounding`) and **payment frequency** `p`
  (`Loan.payment_frequency`) are separate fields:

  The choice values are the engine's `StrEnum` values, so a loan's field goes to the engine as
  it is: compounding `monthly`, `semi_annual`, `annual`, `daily`, `simple`; payment frequency
  `weekly`, `bi_weekly`, `semi_monthly`, `monthly`, `quarterly`, `annual`; payment type
  `blended`, `fixed_principal`, `interest_only`, `custom`.

  | compounding | m | | payment frequency | p |
  |---|---|---|---|---|
  | monthly | 12 | | weekly | 52 |
  | semi-annual | 2 | | bi-weekly | 26 |
  | annual | 1 | | semi-monthly | 24 |
  | daily | 365 | | monthly | 12 |
  | simple (none) | — | | quarterly | 4 |
  | | | | annual | 1 |

- **Effective periodic rate** for a payment period: `i = (1 + j/m)^(m/p) − 1`. With *simple*
  compounding `i = j/p`. Defaults: compounding = monthly, payment = monthly (so `i = j/12`);
  a *mortgage* defaults to semi-annual compounding (Canadian practice). A 0 % loan has `i = 0`
  (payment = principal ÷ n).
- **Daily-balance basis** (`Loan.daily_balance_basis`, lines of credit and loans the lender
  charges on the daily balance): interest = Σ over days of `end-of-day balance × j / 365`
  (actual/365, leap years included as 365), summed over the statement period and rounded once
  per statement period. Compounding must then be *daily* or
  *simple* — any other combination is refused by the FN-01 validation service.
- **Number of payments** `n = term_months × p / 12` must be a whole number (60 months weekly =
  260; 1 month weekly is refused with a plain message). The schedule's horizon is the
  **amortisation period** (`amortisation_months`, default = `term_months`); when the term is
  shorter (a 5-year term on a 25-year mortgage) the balance left at the end of the term is the
  renewal balance, shown as such.

### 2. Arithmetic and rounding

- Intermediate values (the periodic rate, the annuity factor) are computed in a local
  `decimal.Context(prec=28)` with the default **half-even** rounding of the context — 28
  significant digits, made explicit so no caller's context leaks in. Money is then rounded
  **ROUND_HALF_UP to the cent** (`quantize(Decimal("0.01"), ROUND_HALF_UP)`): the payment once,
  and the interest of each line.
- **Blended payment** (annuity): `PMT = (P − B·(1+i)^−n) · i / (1 − (1+i)^−n)` where `B` is the
  balloon (0 without one), rounded **half up to the cent once**. A lender's stated payment
  (`payment_type = custom`, `payment_amount`) replaces it.
- **Per line**: `interest = round_half_up(opening × i, 0.01)` (daily basis: the period's daily
  sum, rounded once); `principal = payment − interest`; `closing = opening − principal`. Every
  stored money value has 2 decimals; nothing is rounded twice.
- **Final-payment residual**: the last line pays `opening + interest` (the balloon included),
  so the closing balance is exactly `0.00` (or the renewal balance at the end of a shorter
  term). The difference against
  the regular payment is the residual (≤ a few cents on ordinary loans; FN-02 fixtures assert
  `≤ 0.01` per payment period on the balloon adjustment).
- **Fixed principal**: `principal = round(P − B) / n` per line, the last absorbing the cents.
  **Interest-only**: payment = interest each period, the principal (whole amount) on the last
  line; an interest-only loan therefore has no separate balloon.
- **Negative amortisation** (a custom payment below the interest due) is allowed but flagged on
  every affected line.

### 3. Dates

- Payment dates come from the first payment date and the frequency (FN-02-T05): monthly dates
  keep the first payment's day, clipped to month end (31 Jan → 28/29 Feb → 31 Mar — the anchor
  stays 31; a day-30 start stays on the 30th); semi-monthly is the 15th and the last day of the
  month; weekly / bi-weekly add 7 / 14 days.
- `Loan.roll_to_business_day` (default off): a date on a weekend or federal statutory holiday
  moves forward to the next business day. Rolling one date never moves the later anchors (the
  next date is computed from the unrolled sequence). **Interest follows the actual date only for daily-basis loans**; a
  periodic loan's interest stays the periodic amount (its date moves, its maths doesn't).
- `disbursement_date ≤ first_payment_date` always (validation). The first period's interest on a
  periodic loan is a full period's `i` whatever the gap (lenders' convention); a daily-basis loan
  accrues from the disbursement date.

### 4. Rate changes in the middle of a period

A rate change (`LoanRateChange`: effective date, new rate, reason) is applied according to
`Loan.rate_change_basis`:

- `next_period` (default for periodic loans) — the old rate applies to the whole period in which
  the change falls; the new rate starts with the first period that **begins** on or after the
  effective date. The remaining balance is **re-amortised over the remaining payments** (the
  blended payment is re-computed from that period on; the term does not move).
- `split_by_days` — the period's interest is split by days: `opening × j_old × d_old / 365 +
  opening × j_new × d_new / 365`, rounded once. Daily-basis loans **always** split by days
  (their interest is daily anyway); the setting is ignored for them.

**Extra / early repayment**: an extra payment goes entirely to principal on its date; the
regular payment stays the same, so the term shortens (the last payment absorbs the residual).

### 5. Schedule versions; posted lines are immutable

- A schedule is a `LoanScheduleVersion` (loan, version number, reason, created by/at, `active`)
  with its `LoanScheduleLine`s (number, date, opening, payment, interest, principal, closing,
  cumulative interest, status *scheduled / posted / skipped*, posted journal). Exactly one
  version per loan is active (FN-02-T03).
- Every recalculation event — rate change, extra or early repayment, payment holiday,
  restructure — creates a **new version** with its reason (audited). Lines **dated before the
  event date and every posted line are copied unchanged** (byte for byte — same amounts, same
  status, same journal link); only later lines are regenerated from the copied closing balance.
  A Hypothesis property test (FN-02-T10) checks the posted prefix invariant.
- A posted line is never edited or deleted. To change something already posted: reverse its
  journal (C-02, a reversal entry with a reason) — the line returns to *scheduled* in the next
  version — then recalculate.
- A loan's **terms** are editable only while it is a *draft*. After activation every change is an
  event (rate change / restructure), so the history of what was agreed and when is complete.

### 6. Posting model (FN-01 disbursement, FN-03 payments)

All loan entries are posted through `numo9.ledger.services.post_journal()`; they are ordinary
entries in **both books** (`book = both`); shareholder loans are tagged on the loan for the tax
book reports (FN-05) but post the same lines.

| event | borrowed loan | lent loan |
|---|---|---|
| disbursement | Dr bank (or dealer / clearing account) · Cr loan liability | Dr loan receivable · Cr bank |
| scheduled payment | Dr loan liability (principal) + Dr interest expense (interest) · Cr bank (payment) | Dr bank · Cr loan receivable + Cr interest income |
| period-end accrual (FN-03) | Dr interest expense · Cr accrued interest (reversed on the payment date) | Dr accrued interest receivable · Cr interest income |
| capitalised fee | Dr interest expense (or the asset's clearing account) · Cr loan liability; the fee joins the financed principal | mirror |
| expensed fee | Dr interest expense · Cr bank on its date; the schedule is unchanged | mirror |
| LOC draw / repayment | Dr bank · Cr LOC liability / Dr LOC liability · Cr bank | — |
| write-off (lent) | — | Dr bad-debt / loan-loss expense · Cr loan receivable |

- **No double posting**: a disbursement is either posted by Numo9 *or* linked to an existing
  posted journal entry that already contains it (for example the bank transaction recorded when
  the money arrived). The loan keeps one disbursement entry (`Loan.disbursement_entry`); a second
  post or link is refused, and linking posts nothing.
- **Existing loans** entering Numo9 mid-life open with their balance at the conversion date
  through the C-05 conversion balances (one conversion line on the loan's liability account)
  when the loan predates the conversion date; otherwise the opening balance is posted (or
  linked) like a disbursement on its "as at" date.
- **Ledger accounts** are created by the loan account provisioner (FN-01-T06): one liability (or
  receivable) **sub-account per loan** under the Loan / LOC parent, plus shared interest expense
  (or income) and accrued interest accounts. GIFI defaults: 3140 *Long-term debt* (term loans,
  vehicle, equipment, mortgage, lease-type financing), 2780 *Due to shareholder(s)/director(s)*
  (borrowed from a shareholder), 2701 *Loans from Canadian banks* (lines of credit, current),
  8710 *Interest and bank charges* (interest expense), 8094 *Interest from other Canadian sources*
  (interest income), 2629 *Interest payable* / 1067 *Interest receivable* (accruals), 1300 *Due
  from shareholder(s)/director(s)* and 2360 *Long-term loans* (lent loans).
- **Currency**: a loan in another currency than the base is stored and scheduled, but its
  entries wait for R-02 (foreign-currency posting): activation refuses it until then, as R-01 does
  for invoices and bills.

### Consequences

- Good: every number on a schedule is reproducible from the stored fields; the lender's letter is
  matched to the cent; the posted past is safe from recalculation; one posting path keeps the
  ledger's rules (locks, approvals, two books) for loans too.
- Good: the `Loan` model (FN-01-T03) has exactly the fields FN-02 needs (rate converted with
  `/ 100`, enum values passed as they are): `principal`,
  `nominal_annual_rate`, `compounding`, `payment_frequency`, `term_months`,
  `amortisation_months`, `payment_type`, `payment_amount`, `balloon_amount`,
  `first_payment_date`, `disbursement_date`, `roll_to_business_day`, `rate_change_basis`,
  `daily_balance_basis`.
- Bad: more fields than a lender's letter shows — mitigated by the five-field quick form with the
  rest under "More terms" and sensible defaults.
- Bad: `Decimal` power with a fractional exponent is slower than floats — negligible at 360 lines
  (measured < 5 ms); the client preview uses a TypeScript port parity-tested against Python.

### Confirmation

- FN-02 reference fixtures (12 loans from two independent calculators) pass with tolerance 0.00 on
  the payment and ≤ 0.01 on the final adjustment; a Hypothesis harness compares 10,000 random loans
  with numpy-financial (FN-02-T11).
- The posted-prefix property test (FN-02-T10) and the disbursement single-posting acceptance test
  (FN-01-T17) run in CI; `lint-imports` keeps journal-line writes inside the ledger services.

### Implementation notes (FN-02)

Conventions the FN-02 engine (`numo9.finance.schedule`) fixes where this record leaves a choice;
the user guide [Loan schedules](../user-guide/loan-schedules.md) explains them to accountants.

- **Payment number of an event** — an event applies from a payment number (`from_n`) worked out
  when it is recorded: a rate change from the first period starting on or after its date, the
  other events from the first payment due on or after it, but never from a kept (posted or
  earlier) payment. It is stored with the event, so later recalculations replay it identically.
- **Payment holiday** — the skipped lines pay nothing (status *skipped*), their interest is
  capitalised, and the balance is re-amortised over the remaining payments (the term does not
  move). The last payment can't be skipped.
- **Restructure** — from its payment: any of a new rate, a new number of remaining payments (the
  term moves), a new payment type or the lender's payment; then re-amortised.
- **Rate change** keeps the term (re-amortised payment); keeping the payment and moving the
  payoff date instead is a restructure with the lender's payment.
- **Daily-basis term loans** — interest runs actual/365 from the previous actual payment date (the
  disbursement date for the first) to the actual payment date.
- **Browser preview** — the TypeScript port (`frontend/src/finance/schedule/engine.ts`) uses exact
  `bigint` ratios; `parity.json`, written by the Python engine, keeps both identical (FN-02-T13).

### Implementation notes (FN-03)

How FN-03 applies §6 (the user guide [Loan postings](../user-guide/loan-postings.md) is the
posting map for accountants):

- **Journal types** — `loan_disbursement`, `loan_payment`, `loan_accrual` in the C-03 catalogue
  (`JournalType`); accruals are category *Adjusting*.
- **Once per line** — a `LoanPosting` row per posting with an idempotency key (loan, version,
  payment number) and one payment row per loan and payment number; every path (daily job, bank
  match, post now) posts under a row lock on the loan.
- **Accrual reversal** — the plan's "reversed on the first day of the next period" (C-03
  `auto_reverse_on` = month end + 1 day) is used rather than "reversed on the payment date": the
  automatic reversal job does it with no link to the payment, and a schedule recalculated after an
  accrual needs no correction.
- **Locks** — a payment dated in a locked or closed period is *held* with the lock's message and
  posts on its own date once the date is open; it is never moved.
- **Foreign-currency loans** still don't post automatically (their payments are refused with
  `finance.posting.foreign_currency`): the revaluation of R-02 is the way for now.

## Pros and cons of the options

### Option 1 — stored conventions, effective periodic rate, versioned schedules

- Good, because it matches lenders to the cent and keeps the posted past immutable.
- Good, because each convention is visible and editable per loan.
- Bad, because the model has more fields (mitigated by progressive disclosure).

### Option 2 — single APR, float maths

- Good, because it is simple to enter.
- Bad, because an APR hides the compounding (wrong for every Canadian mortgage) and floats drift
  by cents over 360 payments.

### Option 3 — recompute everything, post adjustments

- Good, because there is only ever one schedule.
- Bad, because already-posted interest would be "corrected" behind the accountant's back, the
  audit trail loses what the schedule said when each entry posted, and locked periods would
  receive adjustments.

## More information

- Phase plan: `docs/phase_plans/Phase_2_Operations_Finance_and_Two_Books.md` §6.3 (FN-01…FN-05),
  §3.4 flow F4, §3.5 "Loan schedule mismatch" message.
- Related: ADR-0003 (posting engine), ADR-0007 (bank accounts, Loan / Line of credit types),
  ADR-0008 (two books).
- Revisit when R-02 (foreign-currency posting) merges, to lift the base-currency restriction.

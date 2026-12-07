# Tax payments (G-09) — UNDERSTAND note: obligation sources and posting rules

| | |
|---|---|
| **Status** | **proposed — for the project lead's approval** (G-09-T01 acceptance "rules table approved"); the code of G-09-T03 … T18 follows this table, and any change the project lead asks for is made here first |
| **Date** | 2026-12-06 |
| **Deliverable** | G-09 Tax Payments (phase plan §6.3), on the P-06 provider adapter ([ADR-0017](../adr/0017-tax-payment-route.md)) |

## 1. What exists, what changes

- **Exists:** the liabilities are in the ledger — GST/HST and QST returns (G-03 / G-04: line
  113 C / 213 of the filed return), payroll source-deduction remittances (N-07: `Remittance` with
  its components, due date and the `mark_paid` hook that posts the payment), the corporate tax
  computation (G-08: the confirmed version's balance due and the next year's instalment schedule),
  the posting engine (C-02), bank accounts (F-01), approval limits (A-03), lock dates (A-05),
  documents (A-06), jobs (A-08). The provider adapter (P-06) sends money and reports statuses.
- **Missing:** a list of everything owing by registration and period, and a way to pay it from
  Numo9 with idempotency, status tracking, confirmation, posting and the downstream "paid" marks.
- **Done means (deliverable acceptance):** a GST period with net tax 1,234.56 paid through the
  test provider posts exactly 1,234.56 to GST/HST payable and the chosen bank account, marks the
  period paid and stores the confirmation; a second "pay" for the same period is refused; the
  assisted route records the same posting; the payroll remittance calendar shows "paid" after
  confirmation. (This branch builds T01 … T18; the assisted route, scheduling, receipts, API and
  screens are T19 … T38.)

## 2. Obligation sources (`TaxObligation`, one per natural key)

| Type | Source (read only) | Registration / program account | Period | Due date | Amount due | Natural key |
|---|---|---|---|---|---|---|
| `gst_hst` | the period's **filed** GST/HST return (G-03): line **113 C** (net tax after instalments / rebates, incl. other debits) — before filing, the draft's 113 C, flagged *return not filed* (warn, not block) | the period's RT registration (`123456782RT0001`) | filing period start – end (G-03a) | `FilingPeriod.payment_due_date` | 113 C when positive; **negative = refund expected** (status `refund_expected`, never payable) | `gst_hst:<period public id>` |
| `qst` | the QST return (G-04): line **213** | the QST registration (`1234567890TQ0001`), agency Revenu Québec | QST filing period | `payment_due_date` | 213 when positive; negative = refund expected | `qst:<period public id>` |
| `payroll_remittance` | the N-07 `Remittance` (CRA row: CPP + CPP2 + EI employee and employer + income tax; RQ row: QPP, QPIP, Québec tax, HSF) | the remittance's RP account (RQ: the same row's agency) | remitting period | `Remittance.due_date` (business-day rolled; accelerated remitters have several per month) | `Remittance.amount` | `payroll_remittance:<remittance public id>` |
| `corp_instalment` | the **confirmed** G-08 computation of year *N*: the instalment schedule for year *N + 1* (monthly / quarterly, prior-year option) | the RC account | the instalment's due date (start = end) | the schedule's date | the schedule's amount | `corp_instalment:<tax year N+1>:<due date>` |
| `corp_balance` | the confirmed computation's step 7: total tax − instalments paid | RC account | the tax year | 2 / 3 months after year end (G-08 rules) | the balance when positive (negative = refund expected) | `corp_balance:<tax year>` |
| `prov_payroll` | configurable provincial payroll tax (e.g. Ontario EHT annual return balance) — only when the organisation turns it on | the provincial account number entered with it | the year | the configured due date | entered / computed amount | `prov_payroll:<jurisdiction>:<year>` |

Rules: `amount_paid` comes **only** from confirmed `TaxPayment`s (and, for payroll, the
remittance's own `paid_amount` recorded by the N-07 manual flow); **a refresh never changes
amounts paid** (G-09-T07); `balance = amount_due − amount_paid`; status `owing` → `partly_paid`
→ `paid`, or `refund_expected`, or `nothing_owing`. A stopped registration (G-03b) keeps its
final period's obligation.

## 3. Posting rules (on confirmation — G-09-T17)

Every payment posts once, through the **C-02 posting engine**, dated the **payment date**
(provider confirmation date, or the date the person records), book **both**, source
`taxpayments.payment` + the payment's public id, in the payment's lock module (period lock
respected: the date must be in an open period of the module).

| Type | Debit | Credit | Lock module | Notes |
|---|---|---|---|---|
| `gst_hst` | **GST/HST payable** (system role `gst_hst_payable`; the component's control account when set) — the amount paid | the source **bank account's** GL account (F-01), or the clearing account when the route settles through one | Tax | The ITC receivable balance stays where the returns' journals put it: Numo9 has no separate "return close" journal (G-03 posts none). **Open question 1** below. |
| `qst` | **QST payable** (`qst_payable`) | bank | Tax | same as GST/HST (open question 1) |
| `payroll_remittance` | **CPP payable, EI payable, income tax withheld** (RQ: QPP, QPIP, Québec tax, EHT payable for the HSF) split by what is still owed per liability | bank | Payroll | **Posted by N-07's `remittances.payments.mark_paid`** (the hook built for G-09): G-09 calls it with the confirmation number and the bank account and links the journal it returns — never a second journal. |
| `corp_instalment` / `corp_balance` | **Income tax payable** (the G-08 tax profile's payable account) | bank | GL | Also records the G-08 `InstalmentPayment` with source `tax_payments` (G-08's "G-09 feed"), which marks the computation out of date (G-08-T11). |
| `prov_payroll` | **EHT payable** (`eht_payable`) | bank | Payroll | |

- A part payment posts what was paid; the obligation stays owing for the rest.
- An **overpayment** is never posted from the pay flow (amount ≤ balance); it needs the explicit
  "record overpayment / credit" path (later task).
- **Cancelled or failed payments post nothing.** A confirmation that arrives twice (webhook
  replay + poll) posts once (unique journal per payment; the payment's status is final).

## 4. Payment rules

- **One in-flight payment per obligation** (database partial unique index on the obligation
  where the status is scheduled / awaiting approval / initiated / submitted / needs review);
  "pay" is refused while one exists — the second click shows the existing payment. A confirmed
  payment is not in the index, so a part payment can be followed by another for what is still
  owing; an obligation with nothing left is refused by the pay service ("second pay refused").
- **Idempotency key** = `<organisation>:<obligation>:<amount in cents>:<attempt>` — the attempt
  counts the payments of the obligation that ended failed or cancelled; a double submit returns
  the existing payment; the provider receives the same key on every retry.
- **State machine:** `awaiting_approval → initiated`; `scheduled → initiated / cancelled /
  needs_review`; `initiated → submitted / confirmed / failed / cancelled / needs_review`;
  `submitted → confirmed / failed / cancelled (provider permitting) / needs_review`;
  `needs_review → submitted / confirmed / failed / cancelled`; `confirmed`, `failed`,
  `cancelled` are final. Every transition writes an append-only `TaxPaymentEvent`.
- **Approval (A-03):** a payment above the initiator's approval limit for document type *tax
  payment* waits (`awaiting_approval`); the approver is never the initiator.
- **Step-up 2FA (A-02):** a payment of 10,000.00 or more (configurable) needs a fresh TOTP code
  (`403 step_up_required` otherwise).
- **Pre-flight (warnings, never silent blocks):** return filed? period locked? source account's
  ledger balance ≥ amount? approval needed? provider healthy? program account valid (BN check
  digit, right program for the obligation)?
- **Never files returns** on the organisation's behalf; payments only.

## 5. Open questions for the project lead

1. **GST/HST and QST netting:** post the payment against GST/HST payable only (as above,
   matching the acceptance "posts exactly that to GST/HST payable"), or first move the period's
   ITC receivable into payable with a "return close" journal (G-03 doesn't post one today)?
   Proposed: payable only now; a G-03 close journal is a separate change if wanted.
2. **Clearing account** for provider routes that debit the bank a day or two later: credit a
   "Tax payments clearing" account on confirmation and clear it from the bank import (F-05)?
   Proposed: credit the bank directly (the provider debits the chosen account); clearing on
   request per provider.
3. **Corporate instalments to Revenu Québec** (Québec corporations pay provincial instalments to
   RQ separately): out of scope until the Client confirms Québec corporate clients.
4. **Provincial payroll taxes:** which provinces to configure first (Ontario EHT proposed).

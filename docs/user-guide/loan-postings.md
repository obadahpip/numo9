# Loan postings: how loan payments reach the books

Every payment on a loan's schedule, every month-end interest accrual and a line of credit's
statement interest post themselves through the same posting engine as every other journal, so the
loan's balance in the general ledger always equals what the schedule says is owed. This page is the
**posting map for loans**: what posts, when, to which accounts, and what Numo9 does when something
doesn't fit. Open a loan and choose the **Postings** tab (**Finance → Loans → the loan →
Postings**). The decisions behind the rules are in [ADR-0010](../adr/0010-loan-engine.md) §6; the
schedule's own numbers are explained in [Loan schedules](loan-schedules.md).

## The posting map

| Event | Journal type | Borrowed loan | Lent loan | Date |
|---|---|---|---|---|
| Disbursement (FN-01) | `loan_disbursement` | Dr bank (or dealer / clearing account) · Cr loan account | Dr loan account · Cr bank | The disbursement date |
| Scheduled payment | `loan_payment` | Dr loan account (principal + any extra) · Dr interest expense (interest) · Cr bank (payment) | Dr bank · Cr loan account · Cr interest income | The payment date — or the bank line's date when it is matched |
| Late fee of an overdue payment | `loan_payment` (on the payment) | Dr interest expense (fee) · the bank credit includes it | Cr interest income | With the payment |
| Bank amount above the payment, as a **loan fee** | `loan_payment` | Dr interest expense (the difference) | Cr interest income | With the payment |
| Bank amount different, as a **variance** | `loan_payment` | Dr / Cr the account you choose | mirror | With the payment |
| Bank amount above the payment, as **extra principal** | `loan_payment` | the extra joins the principal line; the schedule gets a new version (FN-02 extra payment) | mirror | With the payment |
| Month-end accrual | `loan_accrual`, category *Adjusting* | Dr interest expense · Cr accrued interest | Dr accrued interest receivable · Cr interest income | The month end; **reversed automatically** on the 1st of the next month |
| Line of credit statement interest | `loan_payment` | Dr interest expense · Cr bank (the statement's amount) | — | The statement date |

Every loan journal carries the loan as its source (`finance.loan`), so it opens from the loan and
the loan from it; a payment's journal is also linked to its schedule line, which becomes *posted*
and can no longer change. Journals post in **both books** (accounting and tax); tax differences are
tax-adjustment journals (K-07).

## When payments post

Each loan has a **Payments post** setting on its Postings tab:

| Setting | What happens |
|---|---|
| **When the bank line is matched** (default) | The payment posts when you confirm its bank line (an imported statement line or a spend-money transaction). The bank decides the date and the amount. |
| **Automatically on the payment date** | The daily job posts each payment on its date (each organisation on its own local date). Use it when the bank feed isn't reconciled for this account. |
| **Only when someone confirms** | Nothing posts until someone presses **Post now**. |

**A schedule line posts once.** The daily job, a bank match and **Post now** all go through the
same service: whoever is first posts, the others find the journal and post nothing. Each posting has
an idempotency key — the loan, the schedule version and the payment number — and the database
allows one payment posting per loan and payment number.

## Matching a bank line

On **Banking → the account → Reconcile**, a statement line that looks like a loan payment shows a
card: *"Looks like a payment on Vehicle loan — RBC Royal Bank (#14 of 60)"*. It is suggested when
the money moves the right way (out for a loan you owe, in for a loan you lent), the bank account is
the loan's, the amount is within 10 % of the payment (at least $1.00) and the date within the
account's matching window (7 days by default). The chips say why: amount equal or close, days from
the due date, payee is the lender, the loan's reference (or its last digits, "0418") in the text.

The card shows the journal it will post — principal, interest, bank — and the balance after, which
is the schedule's closing balance. **Confirm loan payment** posts that split instead of a single
expense line, and matches the statement line to it. A draft coding a bank rule left on the line is
voided first; a spend-money transaction already posted is voided (its journal reversed) and replaced
by the split.

**When the amount differs** the card asks where the difference goes, and nothing posts until you
choose:

- **Extra principal** (more paid) — recorded as an extra payment on the schedule (a new version,
  the payoff moves earlier); the payment then equals the bank line;
- **Loan fee** (more paid) — interest and bank charges;
- **Variance** (more or less paid) — an account you choose.

The loan's Postings tab lists the same cards under **Bank lines that look like payments**.

## Overdue and held payments

- **Overdue** — a scheduled payment not posted *N* days after its date (the loan's **Overdue
  after** setting, 5 days by default). The organisation's owners, admins and accountants get one
  notification per payment. If the loan has a **late fee**, it is added as a fee line when the
  payment posts, and the bank match expects payment + fee.
- **Held** — a payment dated on or before a lock date (Bank or general ledger), or in a closed
  period, is not refused and **never moved to another date**: it is held with the lock's own message
  ("The General ledger lock date is 2027-12-31 (everyone) …"), the accountants are told once, and it
  posts by itself on its own date once the date is open again (the daily job retries held payments).

The dashboard tile **Loan payments** counts the payments due this week and those overdue.

## Month-end accrual

When **Finance settings → Accrue loan interest at month end** is on (the default), the daily job
posts, on the first day of each month, the interest earned from the last payment date to the month
end: the interest of the payment whose period spans the month end × days elapsed ÷ days in its
period, rounded to the cent. Example: the reference car loan at 31 Dec 2026 — payment 2 (1 Dec → 1
Jan, 31 days, interest 201.03) has run 30 days: 201.03 × 30 ÷ 31 = **194.55**. The accrual is
reversed on 1 January by the automatic reversal, and payment 2 then posts its full interest. If the
schedule changes after an accrual (a rate change), nothing needs fixing: the reversal takes the old
figure out and the payment posts the new one.

## Lines of credit

A line of credit has no schedule of payments: its interest is charged on the bank statement. Record
the statement's interest (**Statement interest**): Numo9 posts **the statement's amount** and shows
its own calculation (actual/365 on each day's balance from the draws and repayments) and the
**variance**. A variance usually means a draw, a repayment or a rate change is missing from the loan.

## Lender statements

On the Postings tab, **Lender statement** compares the lender's figures with the schedule: upload
the lender's CSV or Excel statement (columns named Date, Payment, Interest, Principal, Balance —
any but the date may be missing), or type the rows in from a PDF. Each row is paired with the
schedule's payment of the same date; a figure off by more than $0.01 is flagged with a bar and in
words, and the first difference is summarised: *"The lender's statement shows a balance of
$33,526.68, but the schedule shows $33,524.43 after the 1 Feb 2027 payment. Review the payment or
record a rate change."* Nothing posts from this screen.

## How the books stay right

- The **tie-out strip** on the Postings tab compares the loan account's balance in the ledger with
  the schedule's balance after the payments posted.
- The exceptions engine's rule **Loan balance differs from its schedule** (`LOAN_SCHEDULE_MISMATCH`)
  flags any loan where they differ — for example a payment posted by hand to the loan account.
- `manage.py tieout_loans` runs the same check over every loan (a release gate, like
  `tieout_books`); a property test checks it after every posting of thousands of random payment,
  extra-payment and rate-change sequences.

## What is audited

Every posting writes the journal's own audit event; besides, the loan's history shows *Loan
payment posted*, *Loan payment held*, *Loan payment overdue*, *Loan interest accrued*, *Bank line
confirmed as a loan payment* and *Line of credit statement interest posted*, and the posting rows
(``finance.LoanPosting``), the Finance settings and lender statements are audited field by field.

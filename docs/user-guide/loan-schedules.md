# Loan schedules: how they are calculated

Every loan with regular payments has an **amortization schedule**: one line per payment with its
date, the balance before it, the payment, the part that is interest, the part that repays the
loan (principal), the balance after it and the interest so far. Open a loan and choose the
**Schedule** tab (**Finance → Loans → the loan → Schedule**). This page explains every number on
that tab and the rules Numo9 follows, so a schedule always matches the lender's letter to the
cent. The design decisions behind the rules are in [ADR-0010](../adr/0010-loan-engine.md).

## The summary tiles

| Tile | What it shows | How it is worked out |
|---|---|---|
| **Payment** | The regular payment, the number of payments and the last payment | The level payment that repays the loan at its periodic rate, rounded to the cent; the last payment absorbs the rounding |
| **Total interest** | Interest over the whole schedule, and the **total cost** | The interest of every line added up; total cost = every payment + the fees that were expensed (capitalised fees are already in the amount) |
| **Interest this year** | Interest of the payments made this calendar year, and fiscal year to date | Lines dated from 1 January (calendar) or from the first day of your fiscal year (fiscal, from **Settings → Organisation**) up to today |
| **Payoff date** | When the balance reaches 0.00, and the interest still to pay | The date of the last payment; interest remaining = interest of the lines dated after today |

Each tile has an **Explain** link with the same formula. A line of credit shows its balance owed
instead of a payoff date.

## The conventions

### Rates

- The loan stores the **nominal annual rate** (6.99 % — you can type 6.99, 6.99 % or 0.0699).
- **Compounding** and **payment frequency** are separate terms. The rate for one payment period
  is the effective periodic rate `i = (1 + j/m)^(m/p) − 1`, where `j` is the annual rate, `m` the
  compounding periods and `p` the payments in a year. With monthly compounding and monthly
  payments that is simply `j/12` (6.99 % → 0.5825 % a month). A Canadian mortgage compounds
  semi-annually: 4.79 % with monthly payments is `1.02395^(1/6) − 1` = 0.395 % a month. Simple
  interest (no compounding) uses `j/p`.
- Rates are held to 28 significant digits; money is never a floating-point number.

### Payments and rounding

- **Blended** (principal and interest): a level payment
  `(P − B·(1+i)^−n) · i / (1 − (1+i)^−n)` — `P` the amount, `B` a balloon (0 without one), `n` the
  number of payments — rounded half up to the cent **once**. At 0 % the payment is `(P − B) ÷ n`.
  The car loan of 35,000.00 at 6.99 % for 60 months pays 692.88.
- **Fixed principal**: the same principal `(P − B) ÷ n` (rounded to the cent) every period plus
  that period's interest, so the payment falls over time.
- **Interest only**: each payment is the period's interest; the whole amount is repaid with the
  last payment.
- **Custom**: the payment on the lender's letter. When it is less than the interest due the
  balance grows; those lines are flagged **Balance grows** and the tab warns you.
- **Each line**: interest = opening balance × the periodic rate, rounded half up to the cent;
  principal = payment − interest; closing balance = opening − principal.
- **The last payment** is the opening balance plus its interest: it absorbs the cents left by
  rounding (and pays any balloon), so the closing balance is exactly 0.00. The table says so on
  the last line ("Last payment adjusted −$0.24 for rounding" for the car loan: 692.64).
- A payment larger than what is owed pays the loan off on that line; the schedule ends there.

### Dates

- Monthly, quarterly and yearly payments keep the first payment's day of the month and move to
  the month's last day when it is shorter: a 31 January start pays on 28 February (29 in a leap
  year), 31 March, 30 April … Semi-monthly payments fall on the 15th and the last day of the
  month; weekly and every-two-weeks payments every 7 or 14 days.
- With **Roll payments off weekends and holidays** on, a payment on a Saturday, Sunday or federal
  statutory holiday is made on the next business day. The next payment still counts from the
  original date, and the interest of a regular loan doesn't change.

### Lines of credit and daily-balance interest

A line of credit (and any loan the lender charges on the daily balance) is charged **actual/365**
on each day's closing balance: interest of a statement period = the sum over its days of
balance × annual rate ÷ 365, worked out exactly and rounded **once** per period (a leap year still
divides by 365). A draw counts from its date; a repayment stops counting on its date. Each
statement line shows the draws, the repayments, the interest (paid on the statement date) and the
balance owed. A term loan on the daily balance is charged the same way from the previous actual
payment date to the actual date of each payment.

## Changing the schedule

An active loan's terms can't be edited. Changes are **events**, each recorded with a reason:

| Button | What it does |
|---|---|
| **Change rate** | The new rate applies from the first payment period that starts on or after its effective date; the remaining balance is re-amortised over the remaining payments (the payoff date stays). When the loan says so, the period the change falls in is split by days. Daily-balance loans always count days. |
| **Extra payment** | Goes entirely to principal with the payment you choose — **one time**, or **with every payment** from then on. The regular payment stays, so the loan ends sooner. An extra above the balance owed pays the loan off. |
| **Payment holiday** | Skips one or more payments. Interest still accrues and is added to the balance; the payments after the holiday are recalculated so the loan ends on the same date. The last payment can't be skipped. |
| Restructure (API) | From a date: a new rate, a new number of remaining payments (the payoff date moves), a new payment type or payment. |

Every dialog calculates as you type and shows, before anything is saved: which payments stay
unchanged and from which payment the schedule changes, the totals before → after (payments,
total interest, payoff date) with the difference, and each changed payment (highlighted, with
"Changed" or "No longer needed" in words). **Save version** keeps it.

### Posted payments never move

- Every change creates a new **schedule version** with its reason; the earlier versions stay
  readable (and are listed with what each one changed). Exactly one version is active.
- The lines dated before the change, and **every posted line**, are copied into the new version
  unchanged — same amounts, same status, same journal. Only the later lines are recalculated,
  starting from the copied closing balance. An event dated before a posted payment applies from
  the first payment after the posted ones.
- To change a posted payment, reverse its journal first; the line becomes scheduled again in the
  next version.
- A rate change recorded among the loan's events recalculates the schedule the same way.

## What if I pay extra?

The **What if I pay extra?** card tries an extra amount with every payment: drag the slider or type
the amount (arrow keys ±$10, Page Up / Page Down ±$100; the slider stops at the balance owed).
Interest saved, the new payoff date and the new payment update instantly — they are calculated in
your browser with the same rules as the server. Nothing is saved. **Make it a plan** opens the
extra-payment dialog with the amount filled in, where the server confirms the numbers before you
save. The extra starts with the next payment that isn't posted.

## Chart and table

**Principal and interest** shows each payment split into principal (solid) and interest
(hatched). Use ← and → to move between payments. Choose **Table** for the same numbers by year —
and every payment under **Show every payment**; Numo9 remembers your choice.

## Exporting

**Export PDF** prints the schedule on Letter pages with your organisation's name, the summary and
every payment; **Export XLSX** gives the same lines in a spreadsheet. Both show the active version
(or the version you are looking at).

## For accountants: checking the numbers

The engine is tested against reference schedules worked out by two independent calculators (exact
fractions and a spreadsheet's floating-point formulas) for twelve loans — car, quarterly equipment,
semi-annual mortgage, 0 %, balloon, interest-only, fixed principal, semi-monthly, line of credit,
US dollars, a rate change and an early repayment — to the cent, and against `numpy-financial` on
10,000 random loans (within half a cent per line before rounding).

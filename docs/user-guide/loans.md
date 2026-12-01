# Loans

The loan register (Finance product) records every financing arrangement of the organisation — a
car or equipment loan, a line of credit, a mortgage, a loan to or from a shareholder — with its
terms and its own ledger accounts. Numo9 posts the money paid out once, keeps each loan's
balance in its own account and, with the schedule (FN-02), splits every payment into principal and
interest for you.

## Loan types

| Type | Use it for | What Numo9 sets up |
|---|---|---|
| **Vehicle loan** | A car, van or truck, often paid to the dealer | A long-term debt sub-account (GIFI 3140) under your loans parent |
| **Equipment loan** | Machines, tools, computers | A long-term debt sub-account (GIFI 3140) |
| **Term loan** | A fixed amount repaid over a fixed time (a bank or BDC loan) | A long-term debt sub-account (GIFI 3140) |
| **Line of credit** | Draw and repay as you need | Revolving, interest on the daily balance, interest-only; a current liability (GIFI 2701) |
| **Shareholder loan** | Money an owner lent the company, or the company lent an owner | Due to shareholder (GIFI 2780) — or due from shareholder (GIFI 1300) when lent; tagged for the tax reports |
| **Mortgage** | Property, a long amortization renewed every few years | Semi-annual compounding (Canadian practice); a mortgage sub-account (GIFI 3141) |
| **Lease-type financing** | Payments that finance an asset | A long-term debt sub-account (GIFI 3140) |

Choose **We borrowed** (the organisation owes the money: a liability) or **We lent** (it is owed:
a receivable, GIFI 2360 or 1300; interest goes to revenue).

## Adding a loan

**Finance → Loans → Add loan** — or press **Alt+Shift+L** anywhere (**N** then **L** works too).

1. Pick the **type** card and the **lender** (or borrower) from your contacts; add the contract
   number as the reference — the global search finds the loan by it.
2. Enter the five numbers from the lender's paper: **amount**, **annual rate** (6.99, 6.99 % or
   0.0699 all mean 6.99 %), **term** in months, **payment frequency** and **first payment** date.
3. The schedule card shows the number of payments. Once the loan is saved, its **Schedule** tab
   shows every payment split into principal and interest — see
   [Loan schedules: how they are calculated](loan-schedules.md). Its **Postings** tab shows the
   payments posted, due, overdue or held and how they reach the books — see
   [Loan postings](loan-postings.md).
4. The **accounts** card shows what the loan will use: its own liability sub-account named after
   the loan (for example *2701 Vehicle loan — RBC Royal Bank*), the interest expense account and
   the accrued interest account — existing ones, or new ones with their GIFI codes. Nothing is
   created until you save. Choose the bank account payments come from.
5. **Save** (**Ctrl+Enter**).

**More terms** holds everything else, with defaults: the disbursement date, compounding (monthly
unless the contract says otherwise), payment type (blended, fixed principal, interest only or a
custom payment), rate type, an amortization longer than the term, a balloon, the currency, how a
rate change inside a period applies, rolling payments off weekends and holidays, revolving and
daily-balance interest, the security, and fees (added to the loan, or expensed) once the loan is
saved. The rules Numo9 follows for rates and rounding are in
[ADR-0010](../adr/0010-loan-engine.md).

### What Numo9 checks

Every problem is listed on its field, with the values and the fix: an amount above zero, a rate
from 0 % to 100 %, a balloon less than the amount, the money paid out on or before the first
payment, a term that makes a whole number of payments (weekly payments need a multiple of
3 months), daily-balance interest compounding daily or not at all, a line of credit that is
interest-only or custom.

## Activating and the disbursement

A new loan is a **draft**: its terms can still change. **Activate** it when the terms match the
contract — with the disbursement in the same step: Numo9 posts *Dr bank (or the dealer's clearing
account) / Cr the loan account* for the amount, once.

- If the money is **already in the books** (the bank transaction was recorded when it arrived,
  coded to the loan account), **link that entry** instead: nothing new is posted. Numo9 warns you
  when it sees the same amount on the bank close to the date.
- A loan is disbursed **once**: a second disbursement or link is refused and names the journal.
- Loans in another currency than yours are saved and wait for foreign-currency posting.

Once active, the terms are fixed: changes go through a rate change or a restructure, so the
history of what was agreed stays complete.

## Existing loans

For a loan that started before Numo9, tick **This loan already exists** (or **Add an existing
loan** on the list). Enter the balance owed on a date, the next payment and the payments left.

- When that date is **before your conversion date**, the balance joins the
  [conversion balances](conversion-balances.md) on the loan's account; a finalised conversion is
  corrected by your accountant with a correcting opening journal.
- Otherwise choose the account that holds the balance today (the old bank loan or a suspense
  account): Numo9 moves it to the loan's account — or link the entry that already does.

## Lines of credit

A revolving line has no disbursement: its amount is the **credit limit**. Record each **draw**
(the balance goes up) and **repayment** (it goes down) from the loan; a draw above the limit
tells you how much is still available. Interest is on the daily balance.

## Status

**Draft → Active → Paid off, Refinanced or Written off.** Paid off needs nothing owed; refinanced
and written off ask why. A loan is archived only when nothing is owed. Every change is in the
audit log (scope *finance*) with the old and new values.

## The loans list

**Finance → Loans** lists each loan with its lender, type, rate, balance, next payment and status;
filter by status, type and direction, search, and save views. Press **/** to search, **N** to add.

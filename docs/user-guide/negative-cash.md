# Why Numo9 stops negative cash

F-07 · Deliverable F-07 (gap-27, gap-33, gap-56). Cash in a drawer or an envelope can't be below
zero: if the books say Petty Cash is −994.17, money was spent from it that was never put in, and
the real story — the owner paid personally, or the float was topped up from the bank — is missing
from the books. Numo9 checks every posting that takes money out of a bank or cash account before
it is saved, and asks you to fix the cause instead of letting the balance go negative silently.

## What happened in a migrated organisation

In the books of an organisation migrated to Numo9, two manual journals had been entered
on 15 Jun 2026, both crediting Petty Cash, with no money ever put into the float:

| Journal | Date | Debits | Credit Petty Cash | Petty Cash after |
|---|---|---|---|---|
| 1 — Ontario Corporation | 3 Jun 2026 | Business Fees & Licenses 300.00, Advertising & Promotions 26.99 + 89.10 + 1.13 | 417.22 | −417.22 |
| 2 — Las Vegas Trade Show | 15 Jun 2026 | Travel 576.95 | 576.95 | −994.17 |

The previous system posted both without a word. In Numo9 the same journals are caught as you type them:
someone who isn't an adviser can't post them; an adviser can, but only with a reason that is
kept with the journal. This exact scenario is a test (`backend/tests/test_banking_cash_teardown.py`).

## What is checked

The check runs on **every** way money leaves an account, not only journals: spend money, customer
refunds and supplier payments, transfers, manual journals, payroll runs and bill batches.

For each bank or cash account the posting takes money out of, Numo9 works out the balance:

- at the end of the posting's date, **and**
- on every later day up to today, counting entries already dated after it, **and**
- today.

The worst of these is the one shown. A backdated entry can push a past day below zero even when
today's balance is positive, and that day is named: *Petty Cash would be −994.17 on 15 Jun 2026*.
Entering journal 1 (dated 3 Jun) after journal 2 still shows −994.17 on 15 Jun, because the
later day is the lowest.

Never checked:

- **Credit cards, lines of credit and loans** — they are amounts you owe, so a balance "below
  zero" is normal.
- Postings by Numo9 itself (scheduled jobs, imports, conversion balances, the year-end close).
- **Reversals** — a correction must always be possible. If a reversal leaves an account below
  zero, the Assurance page reports it (see [Afterwards](#afterwards)).

## Your organisation's rule

Each organisation chooses, per type of account, what happens: **Allow**, **Warn — ask for a
reason** or **Block**, separately for advisers and for everyone else. Change it in **Banking →
Banking settings** (`/o/<organisation>/banking/settings`); the next posting follows the new rule.

| Account type | Everyone else (default) | Advisers (default) | Why |
|---|---|---|---|
| Cash / petty cash | Block | Warn | Cash on hand can never be negative. |
| Chequing | Warn | Warn | An overdraft is possible. |
| Savings | Warn | Warn | Some savings accounts allow an overdraft. |
| Clearing | Warn | Warn | Clearing accounts dip briefly while money is in transit. |

A bank account in the chart of accounts that was never set up in Banking is treated as Cash, the
strictest type.

**Advisers** are the accountants of the practice assigned to the organisation. People who aren't
advisers may still post past a *warning* if their role includes the permission *Post a
transaction that takes a bank or cash account below zero, with a reason*
(`accounting.banking.allow_negative`); the roles that keep the books have it.

## What you see

The form shows an inline panel — not a pop-up — above the save button, with the account, the
amount and the day.

| State | What it says | What you can do |
|---|---|---|
| **Warn** | *This would take a bank or cash account below zero* and the shortfall. | Type the reason (at least 10 characters) and save it anyway, or use one of the ways to fix it. |
| **Block** | The same, plus *Who can override: your adviser, or someone allowed to approve negative balances.* | Saving stays off. Fix the cause first, or ask your adviser. The owner can change the rule in Banking settings. |

The reason is stored with the entry — who, when, why and the shortfall — and shown in the
journal and the transaction it belongs to.

## Fixing the cause

The panel's **Ways to fix it** buttons start the entry that was missing, for exactly the amount
that brings the lowest balance back to zero, dated the day of your entry:

| Button | When it is offered | What it opens |
|---|---|---|
| **Fund Petty Cash from TD Chequing ($994.17)** | Another of your accounts (chequing, savings or cash, same currency) can send the amount without going below zero itself — today or on any later day. The best funded one is offered. | The transfer dialog with both accounts, the amount and the date filled in. |
| **Record as owner paid — Shareholder Loan ($994.17)** | Your chart has a Shareholder Loan account (code 2900, or a liability named *Shareholder loan* or *Due to shareholder*). | A new journal: Dr Petty Cash 994.17 / Cr Shareholder Loan 994.17 — the owner paid personally and the company owes it back. |
| **Record money coming in** | Spend money, after the suggestions (the panel shows two buttons at most). | Receive money for the account (a deposit, a refund). |

Credit cards and lines of credit are never suggested as the source: borrowing to fund the float
isn't a fix. Post the suggested entry, then post the original entry again: it no longer goes
below zero.

For the teardown's journal 2, with no other funded account, the suggestion is the one the
accountant would make: **Dr 1000 Petty Cash 994.17 / Cr 2900 Shareholder Loan 994.17**.

## Afterwards

Even with the check, a balance can end up below zero (an adviser's override, an Allow rule, a
reversal, an import). Numo9 still tells you:

- **Balance Sheet** — an asset bank or cash account that is overdrawn at the report date is shown
  under current liabilities as *Bank overdraft — Petty Cash*, with a note, instead of a negative
  asset.
- **Assurance** — the rule `NEG_CASH` reports the account, its lowest balance and the day, with a
  correcting draft journal to review (for example Dr 1000 Petty Cash 994.17 / Cr 2900 Shareholder
  Loan 994.17). See the [Assurance rules reference](../reference/assurance-rules.md).

## Audit log

Every step leaves a trace in **Settings → Audit log**:

| Event | Shows |
|---|---|
| *Posted below zero, with a reason* | The journal number, the reason, the shortfall, where the entry came from (journal, spend money, transfer…) and what the rule said for the account. |
| *Edited* on a *Negative-balance policy* | Who changed the rule for which account type, from what to what. |

## Languages

Every label, message and error of these controls is available in English (Canada) and French
(Canada). The error codes (`ledger.journal.negative_cash` when blocked,
`ledger.journal.override_reason_required` when a reason is needed) stay the same in both
languages.

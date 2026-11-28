# Bank accounts without feeds

F-01-T17 · Deliverable F-01 (gap-27). In Numo9 a bank, credit-card or cash account works the
moment you add it: no bank feed, no statement import, no reconciliation and no plan upgrade is
needed to record money in and out, and nothing else is blocked while you have none. Feeds and
statement imports (F-02) and reconciliation (F-05) are optional extras that check the books
against the bank — they never gate them. The decision is
[ADR-0007](../adr/0007-bank-accounts-never-depend-on-a-feed.md).

## 1. Add the account

Go to **Banking** (`/o/<organisation>/banking`) and select **Add account** (or press `N` `A`
anywhere). The side sheet asks four things:

| Field | What to enter |
|---|---|
| Type | Chequing, Savings, Credit card, Line of credit, Loan, Cash / petty cash or Clearing. The help under each type says what it is for. |
| Name | How the account is called everywhere, e.g. *TD Business Chequing*, *Visa Business*, *Petty Cash*. Unique in the organisation. |
| Institution | The bank or card issuer (Canadian banks are suggested), optional. |
| Currency | CAD by default. It can't be changed once the account has transactions. |

Select **Add account**: *TD Business Chequing is ready.* — with **Record a transaction** as the
next step. Numo9 also creates the account in your chart of accounts, typed from the account type:

| Type | In the chart of accounts | Codes |
|---|---|---|
| Chequing, Savings, Cash / petty cash, Clearing | Current asset (bank) | 1000–1099 |
| Credit card, Line of credit | Current liability | 2100–2199 |
| Loan | Non-current liability (or current, when you say it is repaid within a year) | 2700–2799 |

You can add the last four digits of the account number later; they are stored encrypted and
always shown masked (•••• 4821).

## 2. Record money in and out straight away

- **Spend money** (`N` `S`) — paying a supplier, a card purchase, cash out of the till. Choose the
  bank account, the date, optionally the contact and a reference, whether amounts include tax,
  then the lines: account, description, amount and tax code. Only purchase tax codes are offered,
  and the account's default code is filled in (for example *HST on purchases*).
- **Receive money** (`N` `R`) — money in that isn't an invoice payment: the owner's deposit, a
  refund, interest. Only sales-side tax codes are offered.
- A credit-card payment from chequing is a **transfer** between two of your accounts, not spend
  money — see [Transfers between your accounts](#transfers-between-your-accounts).

Each transaction posts a balanced journal at once: a spend of 113.00 including HST on office
supplies posts Dr Office supplies 100.00 / Dr GST/HST receivable 13.00 / Cr the bank 113.00. The
usual journal rules apply — lock dates, required contacts or attachments set on the account — and
a spend that would take a bank or cash account **below zero** is stopped with the amount it is
short ([Why Numo9 stops negative cash](negative-cash.md)): record the money that came in
first.

## Transfers between your accounts

F-06. Moving money between two of your accounts — funding petty cash from chequing, paying the
credit card, a draw on a line of credit — is one **transfer**, not a spend and a receipt.

Open it with **Transfer money** on the Banking page or an account's page, or press **Alt+T**
(also `N` `T` anywhere in the organisation). The dialog asks:

| Field | What to enter |
|---|---|
| Presets | *Between my accounts*, *Fund petty cash* (chequing → cash) or *Pay credit card* (chequing → card) fill in the two accounts by type. |
| From / To | The account the money leaves and the one it goes to. Each picker shows the account's current balance under it; the ⇄ button swaps them. Only accounts in the same currency are offered (transfers between currencies come with multi-currency). |
| Date, Amount, Reference | The amount is more than 0.00; the reference is optional. |

As you fill it in, Numo9 checks it: the same account on both sides, an amount of 0.00, an
archived account or a locked period is shown before you save. If the transfer would take the
From account **below zero**, the negative-balance panel appears in the dialog **before** you save
([Why Numo9 stops negative cash](negative-cash.md)).

Saving posts **one** journal with two lines — Dr the To account / Cr the From account — so the
two balances move together and the books net to zero. Funding petty cash with 1,000.00 from a
chequing account holding 5,000.00 leaves chequing at 4,000.00 and petty cash at 1,000.00, on the
cards, the registers and the Balance Sheet. The transfer is listed under **Transfers** on both
accounts' pages (money out on one, money in on the other), and the audit log records it as
*Transfer recorded — 1,000.00 from TD Chequing to Petty Cash on 2026-06-15*. Voiding it reverses
both sides.

## 3. See it in the reports

The balance on each account card is the **ledger balance**: the posted transactions of its
account in the chart, the same figure as the trial balance and the **Balance Sheet** (a bank
account under current assets, a card or line of credit under current liabilities, shown as
*owed*). It is never typed in. Open an account to see its transactions with a running balance;
the last row's balance is the ledger balance. You can export the list as CSV or XLSX.

## Reconciliation is optional

Every card shows **Not reconciled — optional** until you choose to reconcile. You can type the
balance of your last bank statement and its date on the account: it is shown beside the ledger
balance so a difference stands out, and nothing depends on it. No screen, report, filing or
action waits for a feed, an import or a reconciliation.

To check the books line by line against the bank, turn reconciliation on for the account — see
[Reconciliation is optional](reconciliation-is-optional.md).

## No bank account yet?

An organisation without any bank account sees **Add your first bank account** on Home and on
Banking — a reminder, not a gate: you can still post journals, invoices and bills. Dismiss it and
it stays hidden for 7 days (for you only).

## Archiving instead of deleting

An account with transactions can't be deleted (*has 1 transaction — archive instead*): archive it.
An archived account disappears from the pickers on new transactions but stays in the reports and
its history; it can be restored. Renaming the account renames its chart account too; the audit
log keeps the old and the new name.

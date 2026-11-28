# Reconciliation is optional

F-05 · Deliverable F-05 (gap-27). Reconciling a bank account means checking each line of the
bank's statement against your books. In Numo9 it is **opt-in per account** and **never blocks
anything**: an account that is not reconciled posts, pays, reports and files exactly like one
that is. Turn it on for the accounts you want to check, leave it off for the others (petty cash,
an account you only keep for history). See also
[Bank accounts without feeds](bank-accounts-without-feeds.md).

## What does not depend on reconciliation

None of these look at whether a line is reconciled:

- posting spend money, receive money, transfers, invoices, bills and journals;
- customer and supplier payments, and their allocation;
- every report (balance sheet, trial balance, bank register, GST/HST return), the period close
  and lock dates;
- payroll and filings.

This is tested: an account with reconciliation off runs every banking, report and payment flow
with no reconciled line (F-05-T15).

## Turn it on for an account

Open the account (**Banking** → the account) and select **Reconciliation settings**:

| Setting | What it does |
|---|---|
| Reconcile this account | On: the **Reconcile** button appears on the account page. Off: the reconcile screens are hidden for the account; nothing else changes. |
| Opening reconciled balance · Reconciled up to | Starting mid-history? Enter the balance your last reconciliation ended on and its date. Statement and ledger lines dated on or before it are covered by that balance. |
| Suggest matches up to (days apart) | How far apart a statement line and a transaction may be dated to be suggested (7 days by default, 0–60). |

Matches made while reconciliation was on are kept when you turn it off; the reconciliation report
still works.

## Reconcile: two panes

Select **Reconcile** on the account page. The statement lines you imported (F-02) that are not
reconciled yet are on the left, oldest first; the focused line has the heavy border. The progress
bar counts them: *38 of 52 lines reconciled*. The notice at the top repeats that reconciliation is
optional, with **Mark account as not reconciled** to turn it off from here.

On the right, four tabs:

| Tab | Use it when |
|---|---|
| **Match** | Numo9 suggests up to three transactions or open invoices, each with a confidence chip (*98 % match*) built from the amount, the dates (± the window), the contact's name and the reference; *Transfer* marks a side of a transfer between your accounts. A line a bank rule already coded shows **Post the line's coding** with the *Rule* chip. Choose one and select **OK**. |
| **Create** | The transaction isn't in the books yet: create a **spend** or **receive** on an account (the account's default tax, included in the bank's amount, or no tax), a **transfer** to or from another bank account, or apply a **bank rule**. It is matched as soon as it is saved. |
| **Find & match** | Search open invoices, bills and existing transactions and tick one or many — one deposit paying three invoices is one match. |
| **Split** | Part of the line matches a document and the rest is something else — a payout of 1,946.30 for a 2,000.00 invoice less a 53.70 fee: match the invoice and create the fee on *Bank fees*. |

Amounts must be **equal to the cent**. In Find & match the totals show the selection, the
statement line and the **difference**; **Match** is enabled only at $0.00 — a mismatch shows the
difference, never a partial match. In Split, **Split and match** is enabled only when *Left to
split* is $0.00. Matching an open invoice records the customer payment for you.

!!! note "Bills"
    Paying a bill by matching it isn't available yet: Numo9 says so plainly
    (*Bills can't be paid from reconciliation yet*). Record the bill payment first, then match the
    line to it in Find & match (it is listed under Transactions).

### Keyboard

You can reconcile without the mouse:

| Key | Action |
|---|---|
| J / K | Next / previous statement line |
| Enter | OK — accept the chosen suggestion |
| 1 · 2 · 3 · 4 | Match · Create · Find & match · Split tab |
| F | Open Find & match |
| S | Open Split |
| Space · ↑ / ↓ | In Find & match: tick the focused row · move between rows |
| Ctrl+Z | Undo the last match (while its snackbar is shown) |
| Esc | Close a window without saving |

### Undo and unreconcile

Every match shows a snackbar for 10 seconds — *Matched to INV-0217* — with **Undo** (or Ctrl+Z).
Undo unreconciles the match with the reason *Undone*. Later, unreconciling asks for a reason.
Either way the line goes back to the list and the change is recorded in the audit trail: who,
when, the match and the reason. A reconciled line dated in a **locked Bank period** can only be
unreconciled by someone with the permission to unlock it; the refusal names the lock.

## The reconciliation report

**Reconciliation report** (from the reconcile screen) shows where the account stands on a date:

- **Summary** — the statement balance (the one you entered for that date, or the opening balance
  plus the imported lines), the **reconciled ledger balance** (the opening reconciled balance plus
  every matched ledger line) and the **difference**; the chip is green at $0.00;
- **Explained by** — the unreconciled statement lines, the **unpresented ledger items** (cheques
  written but not cashed, deposits in transit) and the account's ledger balance;
- the two lists by date, with their totals, and a footnote on the opening balance and on
  unreconciling.

**PDF** and **Excel (.xlsx)** export exactly what the screen shows — same rows, labels and amounts,
on the printed-document baseline; in Excel the totals are formulas. **Print** prints the page.

## Permissions

| Action | Permission |
|---|---|
| See the reconcile screen and the report, export it | `accounting.banking.view` |
| Match, create from a line, split, unreconcile | `accounting.banking.reconcile` |
| Turn reconciliation on or off, the opening balance and the window | `accounting.banking.manage` |
| Unreconcile in a locked Bank period | `accounting.banking.unlock` as well |

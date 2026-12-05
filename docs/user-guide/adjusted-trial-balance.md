# The adjusted trial balance

*For accountants and advisers. K-10 (adjusted trial balance), gap #57.*

The adjusted trial balance is the working trial balance of a year-end or review file: the trial
balance sorted by account code, the **proposed adjustments** you draft beside it (AJE-1, AJE-2 …)
and the **adjusted balance** of every account. Proposed adjustments are drafts: they never touch the
ledger until you post them.

Open it from **Reports → Adjusted trial balance** (or search "AJE" or "adjusted").

## What the columns mean

| Column | What it shows |
|---|---|
| Opening | The account's balance before the period (posted journals only). A credit balance is in brackets |
| Debits · Credits | The posted debits and credits of the period |
| Closing | Opening + Debits − Credits — the ordinary trial balance on the last day |
| Adjustments | One chip per proposed adjustment that touches the account |
| Adj. Dr · Adj. Cr | The debits and credits of the **draft** adjustments |
| Adjusted Dr · Adjusted Cr | Closing + Adj. Dr − Adj. Cr |

Accounts are sorted by code, so assets come first. The check strip under the grid says
**Adjusted = trial balance + proposed adjustments on every line**; it turns red, with the
difference, while one of the drafts isn't balanced.

Choose the period with **From** and **To** (it opens on this financial year) and the book with the
**Accounting · Tax** switch. An adjustment in **both books** shows in both; one in the accounting
book only or the tax book only shows in its own book. The tax book carries its accent border and
label, as on every report.

## Drafting an adjustment

1. Select **+** on the row of the account you want to adjust (the drawer opens with that account
   on a line), or **New adjustment**.
2. Fill in the date (the period end by default), the **journal type** — Adjusting, Reclass or Tax
   adjustment — and the **book**: Both books, Accounting only or Tax only. Tax only always means a
   *Tax adjustment* journal, and each revenue or expense line then needs its **Schedule 1
   category** (see [How the two books work](how-the-two-books-work.md)).
3. Enter the lines. The meter shows whether debits equal credits.
4. **Save draft** (or **Save & next** to draft another one).

A draft may be saved unbalanced, or with an archived account: the drawer lists what stops it from
posting, in the same words the journal editor uses. Each adjustment gets the next number (AJE-1,
AJE-2 …); a discarded adjustment keeps its number, which is never reused.

Selecting an **AJE chip** on a row opens that adjustment.

## Posting adjustments

1. In **Proposed adjustments**, tick the drafts to post. Only drafts without problems can be posted.
2. Select **Post selected** and confirm.

Each adjustment becomes a **manual journal** of its type, in its book, dated its date, with the
narration "AJE-n · description". Every posting rule applies: lock dates and closed periods, the
two-book rules and the cash rules. Numo9 says for each adjustment what happened:

- **posted as JE-…** — its journal is in the ledger: the amounts move from the Adjustments columns
  into Debits / Credits, and the adjusted balance doesn't change;
- **sent for approval** — the journal is at or above your organisation's approval threshold. It
  waits for an approver (who can't be its author) and stays in the Adjustments columns until it is
  approved, which posts it. If the approver sends it back, edit the adjustment and post it again;
- **not posted** — with the reason (for example a lock date): nothing was written.

Posted adjustments can't be changed: reverse their journal to undo them.

## Exporting and working papers

**Export** gives the adjusted trial balance as a PDF working paper (Letter), an Excel file (the
totals are formulas; Google Sheets opens it) or a CSV — the same rows and totals as the screen.

**Send to working paper** creates a working paper (a sheet) from one of your templates for this
run's book and period — the built-in **Lead schedule** first, or any practice or organisation
template (see [Sheets](sheets.md)). The working paper opens in Sheets; its ledger figures come from
the posted ledger, so they tie to the Opening, Debits, Credits and Closing columns. Draft
adjustments stay on this screen until they are posted.

## Who can do what

- Anyone who can run reports sees the adjusted trial balance and the proposed adjustments.
- Drafting, discarding and posting adjustments needs the permission to write manual journals.
- Approving a journal sent for approval needs the journal approval permission and a high enough
  approval limit.

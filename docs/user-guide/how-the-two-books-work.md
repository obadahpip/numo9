# How the two books work

*For accountants and advisers. K-07 (two-book engine), ADR-0008.*

Numo9 keeps **one ledger and two books**: the **accounting book** your financial statements come
from, and the **tax book** your corporate return (T2) comes from. They are not two copies of your
entries — the tax book is the accounting book plus the differences you explain.

## Which entries are in which book

Every journal line says which book it belongs to:

| Line | Accounting book | Tax book | Typical use |
|---|---|---|---|
| Both books (the default) | ✓ | ✓ | invoices, bills, payments, bank transactions, ordinary journals |
| Accounting book only | ✓ | — | book amortization that the tax book replaces with CCA, accounting-only reserves |
| Tax book only | — | ✓ | CCA, the non-deductible half of meals, any other book-to-tax adjustment |

Source documents (invoices, bills, payments, bank transactions) are the same fact in both books, so
they always post to both. Only a **Tax adjustment** journal — or Numo9's own year-end, conversion,
CCA and corporate tax postings — can post to the tax book alone. Numo9 refuses a tax-only line on
any other journal and says how to fix it.

## Recording a book-to-tax difference

1. **Accounting → Journals → New journal**, and choose the type **Tax adjustment**. The lines are
   framed in the tax-book colour and labelled **Tax book**: everything you enter changes the tax
   book only.
2. Enter the lines. A tax adjustment never touches a bank account.
3. On each revenue or expense line, choose the **Schedule 1 category** — the Schedule 1 line the
   difference goes on (for example *Capital cost allowance (line 403)*). Its description shows
   under the picker. Numo9 won't post a revenue or expense line without one.
4. Post. Like every posted journal, it can't be edited — reverse it to change it. Find & recode
   can change accounts, tax codes, tracking and contacts, but never a line's book.

## Reading the reports in either book

Every ledger report — trial balance, profit and loss, balance sheet, retained earnings, general
ledger, cash flow — has a **book switch** in its title bar: **Accounting**, **Tax** and, on the
trial balance and statements, **Side by side**.

- The report runs in the book you choose straight away, and Numo9 remembers your choice for that
  report next time.
- A report in the tax book carries the tax-book accent border and the **Tax book** label.
- **Side by side** shows three columns for each period — **Accounting · Adjustments · Tax** — and
  each line reconciles: accounting + adjustments = tax. Drill into an accounting or a tax figure
  to see its lines in that book.

Reports built from documents (aged receivables and payables, GST/HST and QST reports, control
reconciliations) are the same in both books.

## The Book Reconciliation

**Reports → Book reconciliation** proves the two books agree. It opens with a summary card:

> Accounting NI · Adjustments · Tax NI · Difference **0.00 ✓**

Below it:

- **Schedule 1 — net income for tax purposes**: accounting net income, the additions and the
  deductions grouped by Schedule 1 category (accounting-only entries without a category are listed
  as such), and tax net income;
- **Differences by account**: each account where the books differ, with its accounting balance,
  accounting-only and tax-only entries and its tax balance. Open an account to see the journals
  behind the difference and go to any of them.

The difference is always 0.00. If it ever isn't, the card turns red and the exceptions board shows
**Books out of balance** — contact Numo9 support with the report.

## Opening balances and year end

- **Conversion**: when you enter opening balances, each line has an optional **tax column**.
  Leave it empty when the tax balance is the same; enter the tax book's balance when it differs
  (undepreciated capital cost, a reserve the tax book doesn't have). The tax column must balance
  too, and receivables and payables open the same in both books.
- **Year end**: closing the year rolls revenue and expenses into Retained earnings **in each
  book**: the one Retained earnings account carries an accounting and a tax balance.

## Exceptions that watch the two books

| Exception | What it means | What to do |
|---|---|---|
| Books out of balance | The two books don't reconcile for the financial year to date | Open the Book reconciliation; contact support |
| Tax-only line without a category | A posted journal changes revenue or expenses in the tax book without a Schedule 1 category (an import, an older entry) | Reverse it and post it again as a tax adjustment with its category |

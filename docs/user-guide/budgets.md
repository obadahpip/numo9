# Budgets and budget vs actual

Budgets are part of the **Accounting** product. A budget plans your revenue and expenses month by
month for one fiscal year; the **Budget vs actual** report then compares the plan with what was
posted, and the commitment report shows how much budget is left for new purchase orders.

## Creating a budget

Go to **Accounting › Budgets** and choose **New budget**:

- **Name** — unique in the organisation, e.g. *FY2026 operating*.
- **Fiscal year** — numbered by the calendar year it **ends** in. With a 31 March year end,
  FY2026 runs from 1 April 2025 to 31 March 2026. The budget keeps the months of its year even if
  the year end changes later.
- **Version** — **Original** or **Revised**. You can have several budgets for a year, e.g. the
  original plan and a mid-year revision.
- **Book** — the **Accounting book** (the default) or the **Tax book**: the book the actuals are
  read from. See [How the two books work](how-the-two-books-work.md).
- **Start from** — another budget whose amounts the new one starts with (useful for a Revised
  budget), or an empty budget.

A budget plans **revenue and expense accounts** only (the income statement).

## The budget grid

The grid has one row per **account** — or per account and **project**, to plan a job's revenue and
costs — and one column per month, with the row's total on the right and the **net** (revenue −
expenses) of each month under the grid.

**Add rows** picks the revenue and expense accounts to plan and, optionally, a project. A row
without a project plans the whole account.

Typing works like a spreadsheet:

| Key | Does |
|---|---|
| Tab / Shift+Tab | Next / previous month |
| Enter or ↓ | Same month, next row |
| ↑ | Same month, previous row |

Amounts are read the way you type them: *1,000*, *1 000,50* or *(250)* for a negative amount. Rows
can't be dragged, deleted or added by Enter: the grid's rows are the accounts you planned. A month
left at zero is simply not planned.

**Save** writes the whole grid at once. If a row can't be saved — an unknown account, a
balance-sheet account, a project that doesn't exist, the same account and project twice, an
amount with more than two decimals — Numo9 lists every problem with its row, and **nothing** is
saved until they are fixed.

### Fill helpers

Tick the rows you want to fill, then choose a helper. The new amounts appear in the grid
straight away; nothing is saved until you choose **Save**.

- **Copy last year's actuals** — the same months one year earlier, from the budget's book (for a
  project row, that project's lines only).
- **Change by %** — every month raised or lowered by the percentage you give (*5* or *-10*).
- **Spread evenly** — the annual amount (or, if you leave it empty, the row's current total) in
  equal months: 12,000.00 becomes 1,000.00 a month. Cents that don't divide go to the last month,
  so the months always add up to the total.
- **Spread by last year's pattern** — the annual amount in proportion to last year's monthly
  actuals. Without any activity last year it spreads evenly.

### Import and export

**Export XLSX** downloads the grid: *Account code*, *Account name*, *Project*, one column per month
(*2026-01* …) and a *Total*. Edit it in Excel or Google Sheets and **Import XLSX or CSV** it back:
Numo9 first checks the file and tells you how many rows and amounts it holds, or lists the
problems with their row in the file; **Import and replace** then replaces the grid. A file
exported and imported again gives back exactly the same grid. Month headers may also be written
*Jan 2026*; the *Account name* and *Total* columns are ignored.

### Approving

**Approve** makes the budget read-only. The approved budget is the one the reports use by default:
for each fiscal year, book and version there is at most one approved budget — Numo9 tells you
which one is already approved if you try a second. **Back to draft** reopens it for changes;
**Archive** keeps an old budget for the record without listing it.

## Budget vs actual

**Reports › Budget vs actual** (also the link on the grid) shows, per account:

- **Budget** — the budget's amounts for the months of the period;
- **Actual** — the posted amounts of the period in the budget's book (drafts never count);
- **Variance** = actual − budget, and **Variance %** of the budget;
- an **assessment**: *Favourable*, *Unfavourable* or *On budget*. Revenue above budget and
  expenses below budget are favourable. The word is always shown — the colour only repeats it.

Accounts with spending but no budget appear with a zero budget, so unplanned spending is never
hidden. Totals for revenue and expenses and **net income** close the report.

Parameters: the **budget** (by default the approved Revised budget of the year, else the approved
Original), the **period**, a **comparison** column with the actuals of the previous period or the
prior year, a **project**, and **Rows by project**.

Every figure drills down: a **budget** figure opens the budget lines behind it (month, project,
amount — their total is the figure), an **actual** figure opens the posted lines and their source
documents. A variance has no drill: it is a difference.

## Remaining budget on purchase orders

The **commitment report** (Purchases › Purchase orders › Commitments), grouped by account, shows
for each account the **budget** for the year in the approved budget of the accounting book,
what was **spent to date**, the **open value** of purchase orders not billed yet and the
**remaining budget** = budget − spent − open value. A negative remaining budget is said in words:
*$400.00 over budget*. The note under the table names the budget used.

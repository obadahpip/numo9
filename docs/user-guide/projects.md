# Projects and project profitability

Projects are part of the **Accounting** product: every package with Accounting can track what
each job earns and costs — there is no add-on to buy.

A project is a job you want to see the profit of: a kitchen renovation, a store fit-out, an audit
engagement. You give it a budget, tasks with estimates, a customer (or none, for an internal
project), and you choose it on the lines of your invoices, bills, expense claims and journals.
Numo9 then shows the project's **revenue, costs and margin** at any time.

## Creating a project

Go to **Projects** and choose **New project**:

- **Code** — a short identifier shown on lines and found by the search, e.g. *RENO-24*. It is
  unique in the organisation (*reno-24* and *RENO-24* are the same code), at most 20 characters,
  without spaces.
- **Name** and **Customer** — the customer must have the Customer role; leave it on *Internal
  project* for work that isn't for a customer.
- **Start date**, **End date** (not before the start).
- **Budgeted revenue**, **Budgeted costs** and **Target margin %** — the margin the project
  should make. The margin colour compares the actual margin with it.

On the project page, **Tasks** lists the work with an **estimate in hours** and an **hourly
rate**; the estimate value is hours × rate. [Timesheets](timesheets.md) record time against tasks:
time on a task is billed at the task's rate, else at the project's **hourly rate**, else at the
person's rate.

## Choosing a project on a line

Invoices, bills and the other documents use the same line grid. The **Project** column is
optional and hidden until you need it: open **Columns** above the lines and tick **Project**.
Numo9 remembers the choice. Type the project's code or name to pick it — active and on-hold
projects are offered. Manual journals take a project per line too.

One line has one project. To split a cost between two projects, split the line in two.

### Accounts that require a project

In the chart of accounts, an account can be set to **Every line needs a project** (for example
your job materials or subcontractor accounts). A line on that account without a project is
refused when you approve or post, with a message naming the line and the account:
*Line 2: 5150 · Freight requires a project — choose one for the line.*

## Reading a project

The **Projects** list shows every project as a card or in a table (the toggle is remembered),
with its revenue, costs and margin. The margin chip is coloured and always says it in words:

| Colour | Means |
|---|---|
| Green — *On target* | The margin % is at or above the project's target (or zero or more without a target) |
| Amber — *Below target* | The margin % is positive but below the target |
| Red — *Losing money* | The margin is below zero |

The project page shows **Budget · Actual · Remaining · Margin %** at the top and **budget vs
actual** for the period you choose (this month by default):

- **Revenue** — invoice and credit-note lines (and journal lines) on revenue accounts;
- **Direct costs** — bill, expense-claim and journal lines on expense accounts;
- **Time at cost** — approved time at its cost rate (see
  [Timesheets and time approval](timesheets.md)): hours × the person's cost rate, each approved
  entry counted once;
- **Margin** — revenue − direct costs − time at cost.

Only posted lines count: drafts don't, and a reversed journal cancels itself out. Lines on
balance-sheet accounts — a customer deposit, materials bought into inventory — are not part of
the project's profit.

**Every figure opens its lines.** Choose a revenue or cost figure: the panel lists the lines
behind it (their total is the figure), and each line opens its invoice, bill, claim or journal.

The **Project profit and loss** report (Reports → Financial) shows every project's figures for a
period side by side, with the same numbers as the project pages; filter it by project, status or
tracking category.

## Completing and archiving

Change the status on the project page:

- **On hold** — still takes lines; it's a reminder for you.
- **Completed** — the project still takes its final invoice (revenue), but **no new costs or
  time**: a bill or journal line with a cost on it is refused — *FIT-07 is completed, so it
  doesn't take new costs or time. Reopen the project (status: Active) to record this, or choose
  another project.* Reversing an earlier posting is still possible.
- **Archived** — takes nothing new and leaves the list (the **Archived** chip shows it). Its
  lines and reports keep it.

A project that is used on any line can't be deleted — archive it instead. A project that was
never used can be deleted.

## Finding a project

Type the project's code (or part of it, or its name, or the customer) in the search bar
(**Ctrl+K**): the project opens from the result.

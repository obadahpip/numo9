# Accountant guide — part 1: workspace, migration and the core books

For accountants and bookkeepers who work in Numo9 for their clients or their own organisation.
Part 1 follows the order of a new engagement: set up the practice workspace, bring the client's
books in, then run the day-to-day books. [Part 2](accountant-part-2.md) covers tax, the two books,
inventory and finance, payroll, Sheets, reports and the period close. Each section links to the
detailed page of the user guide.

## 1. The practice workspace

### How do I find a client organisation quickly? { #directory }

Your home is the **directory** (`/p/<practice>/directory`): every organisation the practice
serves, with status chips (*Trial 12 d*, Paid, Demo, Read-only, Archived).

- Press `/` and type part of a name or a Business Number — results update as you type.
- `F` opens the filters (status, province, package, group, tag, staff); each option shows how many
  organisations match.
- `Enter` opens the selected organisation; `Ctrl`/`⌘` + `Enter` opens it in a new tab.
- `Ctrl`/`⌘` + `K` anywhere opens *Go to organisation*.

### How do I keep the views I use every day? { #saved-views }

Arrange the columns (drag them, or `Alt` + `↑`/`↓`), set the filters, then *Save current view*.
Your views are listed on the left; one can be the default that opens first.

### How do I organise clients into groups and tags? { #groups-tags }

*Groups* (`/p/<practice>/groups`) are a hierarchy — "Payroll clients › Ontario" — and give
**access**: staff assigned to a group with a role (accountant, reviewer, payroll specialist,
read-only) can open every organisation in it and its sub-groups. *Tags* are flat labels for
filtering ("year-end March", "QST"). Both can be set from the directory, one organisation at a
time or in bulk.

### How do I change many organisations at once? { #bulk }

Select organisations in the directory (or *Select all matching*), then choose a **bulk action**:

| Action | What it does |
|---|---|
| Group | Add to, move to or remove from a group |
| Tags | Add or remove tags |
| Staff | Assign or unassign a staff member |
| Settings | Apply a safe setting (for example default payment terms) |
| Message | Send a message to the owners and admins of each organisation |
| Export | A CSV or XLSX line per organisation |

A preview shows what will change for each organisation before you confirm; the result lists every
organisation with its outcome and the before/after values, and can be downloaded.

### How do I assign staff and see who is overloaded? { #staff }

*Staff* (`/p/<practice>/staff`) lists every member with their role, the number of organisations
they can open, their last sign-in and whether they are dormant (no sign-in for the practice's
threshold, 60 days by default). Open a member to assign organisations or groups, suspend or
reinstate them. Changes apply on their next request and are written to each organisation's audit
log.

### Cross-organisation dashboards { #dashboards }

The **practice home** (`/p/<practice>`) shows cards with one number each across the
organisations you can open — each card's link opens the directory filtered to exactly the
organisations it counts — plus the deadlines of the next 30 days, payroll and remittances due,
and the workload per staff member. Practice-wide roles switch between *My organisations* and
*All practice*; *Customise dashboard* reorders and hides cards for you. Service and engagement management: [Set up your services](../user-guide/practice-services.md)
and [Engagements](../user-guide/practice-engagements.md); payroll for clients:
[Running payroll for client organisations](../user-guide/practice-payroll.md).

## 2. Moving a client's books to Numo9 { #migration }

### Starting from another system { #move-to-numo9 }

**Move to Numo9** (Settings › Data, and offered on the empty home of a new organisation) is a
six-step guided flow: conversion date and files → check files → review mappings → dry run →
import and reconcile → finalise and lock. Nothing reaches the ledger until you have seen the dry
run, and every automatic choice is shown as a suggestion with its reason for you to accept,
change or skip.

1. **Conversion date** — usually the start of the current fiscal year. Upload all the export
   files at once; each is recognised (type, encoding, date format, rows) and previewed.
2. **Review mappings** — accounts (type corrections, renumbering, GIFI suggestions), tax codes
   (each source rate to an effective-dated Numo9 code), contacts (duplicates, customer/supplier),
   items and fixed assets. *Accept all safe suggestions* per tab, then resolve the flagged rows.
3. **Dry run** — counts of what will be created, updated, skipped and rejected, with reasons.
   Rejections block the import.
4. **Import and reconcile** — the import runs as a background job; the reconciliation screen
   compares the source trial balance with Numo9's, by account and by month. The large figure is
   the **difference**: it must be **0.00**. *Explain this difference* lists the accounts
   responsible; drill down to the month and the rows.
5. **Exceptions** — the assurance rules run on the imported books and propose draft correcting
   entries.
6. **Finalise** — type `FINALISE`. Lock dates are set at the conversion date and the
   organisation is live.

!!! warning "Finalising can't be undone"
    Until you finalise, an import batch can be undone completely. After finalising, corrections
    are made with journals in Numo9 like any other correction.

Importing the same file again matches what is already there (nothing is duplicated); a delta
taken later only adds what changed.

### Entering conversion balances by hand

For a small organisation without exports, enter the trial balance at the conversion date and the
open invoices and bills: [Entering conversion balances](../user-guide/conversion-balances.md).

## 3. Chart of accounts and journals { #books }

### Chart of accounts

Each organisation starts from the Canadian chart for its province. Add accounts with a code,
type and sub-type; map GIFI codes for the T2 ([GIFI mapping](../user-guide/gifi-and-t2-export.md)).
System accounts (receivables, payables, GST/HST, retained earnings…) are created and used by
Numo9 and can't be removed. An account can require a contact, a tracking category, a project or
an attachment on every line posted to it.

### Manual journals

- **Journal types** say why an entry exists (adjustment, accrual, reclassification, tax
  adjustment…) and set its rules — see
  [Manual journals: types and controls](../user-guide/journal-types-and-controls.md).
- **Approval**: a journal can need approval within the approver's limit; drafts, submitted and
  approved journals are in the approvals inbox. **Recurring journals** post on schedule. See
  [Editor, approval and recurring](../user-guide/journal-approval-and-recurring.md).
- **Automatic reversal** on a date — typically accruals reversed on the first day of the next
  period.
- Posted journals are never edited: correct with a reversal (one click) and a new journal; the
  history keeps both. To move many lines to another account at once, use
  [Finding and recoding transactions](../user-guide/find-and-recode.md) — with undo.

## 4. Sales { #sales }

| Task | Guide |
|---|---|
| Quotes, converting a quote into an invoice | [Quotes](../user-guide/quotes.md) |
| Create, approve and send an invoice | [Creating and approving invoices](../user-guide/invoices.md), [Emailing invoices](../user-guide/emailing-invoices.md) |
| **Change an invoice after it was sent** | [Revising an invoice](../user-guide/revising-invoices.md) |
| Repeat invoices | [Recurring invoices](../user-guide/recurring-invoices.md) |
| Record payments, get paid online | [Receiving payments](../user-guide/receiving-payments.md), [Get paid online](../user-guide/get-paid-online.md) |
| Credit notes and refunds | [Credit notes](../user-guide/credit-notes.md) |
| Reminders and statements | [Invoice reminders and statements](../user-guide/invoice-reminders-and-statements.md) |
| See what is owed | [The sales overview and the invoices list](../user-guide/sales-overview-and-invoice-list.md) |

**Revising an invoice (101 → 101-1).** An approved or sent invoice is changed by saving a
**revision**: Numo9 reverses the original entry and posts the new one in one step, keeps the
customer's number with a suffix (101-1), keeps the payments and the history, and shows the old
version as superseded. If the original was in a GST/HST period that is already filed, the filed
return doesn't change: the difference goes into the next open period as a late adjustment.

## 5. Purchases { #purchases }

| Task | Guide |
|---|---|
| Purchase orders, approval and receiving | [Purchase orders and receipts](../user-guide/purchase-orders.md) |
| Bills, three-way match (order, receipt, bill) | [Bills and the purchases overview](../user-guide/bills.md) |
| Recurring bills, supplier credits | [Recurring bills and supplier credits](../user-guide/recurring-bills-and-supplier-credits.md) |
| Paying suppliers in a batch, cheques | [Batch payments and cheques](../user-guide/batch-payments-and-cheques.md) |
| Early-payment discounts | [Early-payment discounts](../user-guide/early-payment-discounts.md) |
| Expense claims, receipt capture | [Expense claims](../user-guide/expense-claims.md), [Receipt and bill capture](../user-guide/receipt-and-bill-capture.md) |

A bill matched to a purchase order and a receipt is checked line by line; a quantity or price
outside the tolerance needs a decision before approval. Approval limits and "creator can't
approve" apply to bills and purchase orders.

## 6. Banking { #banking }

- **A bank account never needs a feed.** Enter transactions directly (spend money, receive
  money, transfers) or import a statement file (CSV, OFX, QFX); the balance everywhere is the
  ledger balance. See [Bank accounts without feeds](../user-guide/bank-accounts-without-feeds.md).
- **Bank rules** code repeating lines automatically when a statement is imported.
- **Reconciliation is optional** and can be done at any time against a statement balance — it
  never blocks posting or reports: [Reconciliation is optional](../user-guide/reconciliation-is-optional.md).
- Numo9 warns before a payment would take a cash account below zero:
  [Why Numo9 stops negative cash](../user-guide/negative-cash.md).

# The sales overview and the invoices list

**Sales** (`/o/<organisation>/sales`) shows where your invoices stand and what customers owe you;
**Sales → Invoices** (`/o/<organisation>/sales/invoices`) lists them. The overview is the same page
as the [purchases overview](bills.md): one layout, one set of rules. You need *See invoices, their
PDF and emails* (`sales.invoices.view`).

## The sales overview

- **Status tiles** — *Draft*, *Awaiting approval*, *Awaiting payment* and *Overdue*, each with the
  number of invoices and their amount. Drafts and invoices awaiting approval count their total;
  *Awaiting payment* (approved, sent and partially paid invoices) and *Overdue* count what is still
  owed — the total of the invoice's **current revision** (101-1, see
  [Revising an invoice](revising-invoices.md)) less the payments, customer credits and credit notes
  applied to it. Click a tile to open the invoices list on the tab of the same name: the tab shows
  the same count, because both come from the same query.
- **Overdue** means awaiting payment with a due date before **today where your organisation is**
  (its time zone, Settings → General) and something still owed. The line under the tiles names the
  date used.
- **Money coming in** — what customers owe by age of the due date: *Current* (not due yet),
  *1–30 days*, *31–60 days*, *61–90 days* and *Over 90 days* past due. The buckets are the aged
  receivables report's (the same aging engine), and the bar adds up to the *Awaiting payment* tile.
  Credit notes and prepayments not yet used are left out of the bar; the report nets them. Click a
  bucket to open *Awaiting payment* (Current) or *Overdue*.
- **Customers owing the most** — the five customers with the largest amount owed, how much of it
  is overdue and how many invoices are open.
- **Quotes** — how many quotes you have in each status (Draft, Sent, Viewed, Accepted, Declined,
  Expired, Invoiced) and their total. The card isn't shown when your package or role doesn't
  include quotes.

Each card loads on its own. If one can't be loaded it says which, why, offers **Try again** and
shows a **reference** to give support — the rest of the page keeps working. A new organisation
sees zeros and how to create its first invoice.

## The invoices list

### Tabs

*All*, *Draft*, *Awaiting approval*, *Awaiting payment*, *Overdue*, *Paid*, *Credit notes* and
*Void*, each with its count. *Awaiting payment* covers approved, sent and partially paid invoices;
*Credit notes* lists your credit notes (see [Credit notes](credit-notes.md)) — when your package
doesn't include them, the tab stays and explains what is needed. A link from the overview opens the
tab directly (`…/sales/invoices?tab=overdue`).

**All** lists every invoice except voided ones; tick **Show voided** to add them (the *Void* tab
always lists them). Deleted drafts never show.

Each row shows the number the invoice is known by — its current revision's, with the purple
**Revised** badge once it has been revised — the customer, dates, total, amount due and status;
an overdue invoice has the red *Overdue* badge and due date.

### Search, sort and columns

The search box finds an invoice by number (101 or 101-1), reference, customer name or amount.
Click a column heading to sort by it (again to reverse). **Columns** chooses the columns shown
(*Reference* starts hidden) and their order; **Comfortable / Compact** sets the row height. The
list shows 50 invoices a page, however many you have.

### Saved views

**Save view** names the list as it is — the tab, the search, *Show voided*, the columns, the sort
and the row height — and adds it as a chip above the tabs. Click a chip to return to it. When you
change the list after opening a view, **Update** saves the change into the view; **Delete** removes
it. Views are yours: nobody else sees them, and they follow you to another browser.

### Selecting rows and bulk actions

Tick rows, or use the keyboard in the list: **J** and **K** move to the next and previous row,
**X** selects or unselects the row, **Shift+X** selects every row from the last one you chose to
this one (also Space, Shift+↑/↓ and Shift+click). The bulk bar then offers:

| Action | What it does | Needs |
|---|---|---|
| **Approve** | Approves and posts each draft (or sends it to *Awaiting approval* when your organisation's rule asks); approves each invoice awaiting approval — never by the person who wrote or submitted it | `sales.invoices.approve` |
| **Send** | Emails each approved invoice, with its PDF, to the customer's people marked *Include in emails* | `sales.invoices.send` |
| **Send statements** | Emails each customer of the selected invoices one outstanding statement as at today | `contacts.contacts.manage` |
| **Export** | A CSV of the selected invoices at their current revision | `sales.invoices.view` |
| **Print** | One PDF of the selected invoices, in the order selected | `sales.invoices.view` |

A bulk action runs in the background (up to 1,000 invoices at a time); the panel above the list
follows it and, when it ends, says how many rows were done, skipped and failed, and names every
row that wasn't done with the reason — a draft can't be sent, nobody at the customer receives
emails, the invoice is in a locked period… Nothing is skipped silently. **Download every row's
result (CSV)** keeps the record; *Export* and *Print* also link their file. Each invoice is acted
on once, even if the job is interrupted and resumed.

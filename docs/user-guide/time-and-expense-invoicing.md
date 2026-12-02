# Invoicing time and expenses

Bill a customer for the **approved time** people recorded on their projects
([Timesheets and time approval](timesheets.md)) and for the **expenses you pay on their behalf** —
from the invoice itself or from the project. It is part of the **Accounting** product, with
projects and timesheets.

Each time entry and each expense is **billed at most once**: once it is on an invoice it is no
longer offered, until the line is removed or the invoice is voided.

## What can be billed

| Item | When it can be billed | Valued at |
|---|---|---|
| Time entry | Approved and **billable** (the timesheet row's billable flag), on a project whose customer is the invoice's | Hours × the entry's rate (task → project → person, kept when it was submitted) |
| Bill expense | A line of a **posted** bill (awaiting payment, partly paid or paid), marked **billable** to the customer | The line's amount before tax, in the bill's currency |
| Expense claim expense | A line of an **approved** (or reimbursed) expense claim, marked **billable** to the customer | The expense the claim records (before tax that can be claimed back), in the claim's currency |

**Marking an expense billable.** A bill line or an expense claim line is billable when it has a
**project**, the **Billable** flag and the customer to bill — the project's customer unless you
choose another one. A billable line needs both a project and a customer: Numo9 refuses it
otherwise, naming the line. The flag is stored with the line (bills and expense claims API,
imports); a Billable column in the bill and claim editors is not part of this release.

Time is valued in your organisation's base currency and an expense in its own document's currency.
An item in another currency than the invoice is listed with the reason — *"In USD: it can't go on
a CAD invoice — invoice it in USD."* — and can't be chosen.

## Adding billable items to an invoice

1. Open a **draft** invoice (or a new one) and choose the **customer**.
2. Select **Add billable items**. Numo9 saves the draft first, then opens the picker.
3. The picker lists the customer's approved billable time and billable expenses not yet invoiced,
   grouped by **project › task** (expenses under *Expenses*). Filter by project, **Up to** a date,
   or time / expenses only.
4. Tick what to bill: an item, a whole project, or **Select all**.
5. Choose how the lines are made (**Group lines**):

   | Grouping | Lines added |
   |---|---|
   | One line per entry | Each time entry and each expense on its own line (*RENO-24 · Demolition — Alex Morin, 23 Nov 2026: Tear-out*) |
   | One line per task | Time: one line per project and task (*RENO-24 · Demolition — 7:30 h*); expenses: one line per project |
   | One line per day | One line per project and day, for time and for expenses |
   | One summary line | One line per project for its time and one for its expenses |

   Time and expenses are never on the same line, and neither are two projects (each line keeps its
   project for the project's profit and loss). A line whose time is all at one rate reads *hours ×
   rate*; a line mixing rates — and every expense line — is *1 × the total*.

6. Enter a **mark-up on expenses** (%), if you charge one: an expense of 172.00 with 10 % is billed
   189.20. Time is never marked up.
7. The footer shows what is chosen — items, hours, lines — and the **running total** before tax.
   It is worked out by Numo9 exactly as the lines will be added, so the lines you add always total
   what it shows.
8. Select **Add N lines**. The lines go after the invoice's other lines, on your first revenue
   account with its usual sales tax (change them like any line), and are marked **Billed**.

The time entries become **Billed** (they can't be unapproved any more); the expenses stay on their
bill or claim and are simply no longer offered.

**Two people billing the same time at once.** The first one wins; the other is told *"Some of
these items were just billed on another invoice"* and the list is reloaded — nothing of theirs is
added.

## From a project: Invoice unbilled

The project page shows **Unbilled work** — the approved billable time not yet invoiced (hours and
value) and the unbilled billable expenses at cost. **Invoice unbilled** opens a new draft invoice
for the project's customer with the picker on that project. An internal project (no customer) has
nothing to invoice until you set its customer.

## When billed items come back

| You… | What happens to the billed items |
|---|---|
| Delete a billed line on a draft and save | Its entries go back to **Approved** and are offered again |
| Revise a posted invoice and remove a billed line | The same — the revision releases them; lines you keep stay linked to the new revision |
| Delete a draft invoice | All its items are released |
| Void an invoice | All its items are released |
| Credit the invoice **in full** with credit notes | All its items are released (the credit note is recorded with them) |
| Credit part of the invoice | Nothing changes: a partial credit is a price adjustment, the work stays billed |

Billable items are added to **draft** invoices. To bill more for a customer whose invoice is
already approved, start a new invoice (or revise the posted one and type the extra line).

## Where billed time shows

- In **Projects → Time approvals**, the **Billed** chip lists billed time; each entry has the
  **Billed** badge and a link to its invoice.
- On the invoice, the lines carrying billed items are listed under the grid with the **Billed**
  badge.

## The Unbilled work in progress report

**Reports → Projects and time → Unbilled work in progress** lists what can still be invoiced, by
**project** or **customer**: unbilled hours, the time's value, the expenses at cost (the mark-up is
chosen when invoicing) and the total. Parameters: up to a date, a project, a customer and a
currency (expenses in another currency than your base currency are shown with that currency). Its
totals are exactly the items the invoice picker offers. You need *Everyone's time*
(`accounting.time.view`) to run it.

## Who can do it

Adding billable items needs **Create and edit draft invoices** (`sales.invoices.write`); listing
them needs **See invoices** (`sales.invoices.view`). The project's unbilled figures need **See
projects** (`accounting.projects.view`).

## Questions

**Why isn't some time offered?** It isn't approved yet, isn't billable, is on another customer's
project, is already on an invoice (Projects → Time approvals → Billed shows which), or its project
has no customer.

**Can I change a billed line?** Yes — its description, price or tax like any line. Removing it is
what puts its items back.

**What about the invoice's currency?** Time can go only on an invoice in your base currency; an
expense only on an invoice in its own currency.

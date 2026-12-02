# Fixed assets: the asset register

The fixed-asset register is part of the **Accounting** product. It records what the business
owns for more than a year — furniture, computers, vehicles, leasehold improvements — with two
sets of settings side by side:

- the **accounting book**: how the asset is amortized in the financial statements
  (straight-line or declining balance);
- the **tax book (CCA)**: the capital cost allowance class of Schedule II of the Income Tax
  Regulations and its options (half-year rule, Accelerated Investment Incentive, immediate
  expensing).

Open **Fixed assets** from Accounting (`/o/<organisation>/accounting/fixed-assets`, or type *fixed assets* in the search). Old bookmarks such as
`/fixed-assets` or `/FixedAssets` open the register too.

## No setup needed

The register opens straight away on a new organisation — there is no "set a start date" screen.
Its **start date** is worked out for you and shown under the heading:

- your **conversion date** when you entered conversion balances (Accounting → Conversion
  balances): assets bought before then bring in the amortization already taken as *opening
  accumulated amortization*;
- otherwise the **first day of the fiscal year** in which the organisation was created.

Each organisation also starts with six **asset types**, tied to the Canadian chart of accounts:

| Asset type | Cost account | Accumulated amortization | Default book method | CCA class |
|---|---|---|---|---|
| Buildings | 1610 | 1611 | Straight-line, 40 years | Class 1 |
| Furniture and fixtures | 1620 | 1621 | Straight-line, 10 years | Class 8 |
| Computer equipment | 1630 | 1631 | Straight-line, 3 years | Class 50 |
| Vehicles | 1640 | 1641 | Straight-line, 5 years | Class 10 |
| Machinery and equipment | 1650 | 1651 | Straight-line, 10 years | Class 8 |
| Leasehold improvements | 1660 | 1661 | Straight-line, 5 years | Class 13 |

All six post amortization to 6500 Amortization of tangible assets. An asset type maps to exactly
one cost account (a Fixed asset or Intangible asset account), one accumulated amortization
account and one expense account; Numo9 refuses an account of the wrong kind.

## Who can do what

| Permission | What it allows |
|---|---|
| See fixed assets (`assets.view`) | The register, asset types, CCA classes, schedules and the reconciliation |
| Manage fixed assets (`assets.manage`) | Add, import, edit, register and delete draft assets; create them from bills and documents; set up asset types |

Both are Accounting permissions: the roles that keep the books (the owner, admins, the accountant
delegate, practice accountants) have both; roles with read-only access to Accounting see the
register.

## Adding an asset

Choose **Add asset**. The form has three parts:

1. **The asset** — name, number (leave it empty for the next *FA-0001* number), asset type (its
   three accounts are shown under it), serial number, location, purchase date, in-service date
   (amortization and CCA start then) and cost — **net of the sales tax you claim back** as an
   input tax credit.
2. **Accounting book** — the method (straight-line takes a useful life in months, declining
   balance a rate), the residual value, the convention (*full month*: the in-service month
   counts; *half month*: an asset put in service after the 15th starts the next month) and, for an
   asset bought before the register's start date, the opening accumulated amortization.
3. **Tax book (CCA)** — the CCA class and its options. The class picker offers only the classes
   in force on the in-service date (Class 53 ended on 31 December 2025, so it isn't offered for
   later assets) and shows each class's rate, e.g. *Class 8 — furniture, fixtures, most
   equipment · 20 % declining balance*. Type a number (*8*, *10.1*) or a word (*vehicles*).
   Options a class doesn't allow are greyed with the reason.

Choosing the asset type fills the book method, life and CCA class from the type; you can change
any of them.

### The five-year schedule

On the right, the form shows the next five fiscal years of **amortization** and **net book
value** next to **CCA** and **UCC**. It recalculates as you type. For example, a Class 8 asset
of $10,000.00 put in service in the middle of the year gives CCA of **$1,000.00** in year 1 (half
the 20 % rate under the half-year rule) and **$1,800.00** in year 2 (20 % of the $9,000.00
left). When something is missing — the cost, the in-service date, the CCA class — the preview
says what it still needs.

The CCA shown is the asset's own, as if it were alone in its class; the class pools, your
discretionary claim and dispositions are worked out on the CCA schedule.

### Draft and registered

An asset starts as a **draft**: it can be incomplete. **Register** it (or choose **Save and
register**) when it is complete: a cost above zero, an in-service date, a complete book method
and a CCA class. Every missing field is named under the field.

**Registering posts nothing.** The asset's cost is already in the ledger — the supplier bill or
the journal that bought it posted it to the cost account. Registering links the asset to that
line, so the register ties to the general ledger.

A registered asset stays editable; every change is kept in the asset's **History** with the old
and new values. A disposed asset is read-only. Only a draft can be deleted.

## Creating assets from a bill

On an approved bill, the **Fixed assets on this bill** panel lists the lines coded to a
fixed-asset account (only those lines) with a **Create asset** button. Enter how many assets the
line holds — three desks bought on one line make three assets — and Numo9 splits the line's
cost evenly (the cent of difference goes to the last asset). Each asset is named after the line,
bought and in service on the bill date, and linked to the line; the panel then lists them.

The cost of the assets made from a line must add up to **exactly the line's amount net of the
tax you claim back** (the PST you can't claim stays in the cost). A bill in a foreign currency is
converted at the bill's exchange rate.

A bill whose lines carry registered assets can't be voided — remove the assets from the register
first.

## Creating an asset from a document

In the documents inbox, **Create a fixed asset** opens the asset form beside the file. The name
and purchase date are suggested from the file; saving attaches the document to the asset.

## Importing the register

**Import register** reads a CSV or Excel file with one asset per row (download the template for
the columns). Numo9 suggests which column is which — English or French headers — and you can
change it. **Review the file** shows what each row will do (add, update, unchanged, or the
problem and its column) without saving anything; **Import** does exactly that.

- Rows match your assets by **asset number**: importing the same file again changes nothing.
- Give the asset type by name, the CCA class by number, dates as *2026-07-01*.
- For an asset bought before the register's start date, put what was already amortized in
  **Opening accumulated amortization**.
- A complete row is registered; an incomplete one comes in as a draft (or say *draft* /
  *registered* in a Status column).

## The register and its reconciliation

The register lists the assets in tabs — **Draft**, **Registered**, **Disposed**, **All** — with
their counts. Search by number, name, serial number or location, filter by type, choose the
columns, and save a view you use often.

The strip at the top compares the register with the general ledger every time you open it:
*Register $48,200.00 · GL $48,200.00 · Difference $0.00 ✓*. The register's cost of registered
assets is compared with the balance of each type's cost account, and their accumulated
amortization with the accumulated amortization account. When they differ the strip turns red;
**Show what's different** lists each asset type's difference and the journal lines that no
registered asset explains — for example equipment posted to 1620 by a journal that has no asset
in the register yet. Register an asset against that line (or recode the line) and the difference
goes away.

## Questions

**Why does the register show a difference right after I add an asset?** The asset is in the
register but its cost isn't in the ledger yet: create the asset from the bill (or register it
against the journal) that posts its cost.

**Can I change the start date?** It follows your conversion date. Entering or moving the
conversion date moves it.

**Where are depreciation runs?** Book amortization runs and the CCA claim build on the register;
the register already holds every setting they use.

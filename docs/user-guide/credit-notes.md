# Credit notes

A **credit note** gives a customer credit — for a return, an overcharge, a discount agreed after
the invoice. It has its own page, the invoice editor's look with a red **Credit note** chip, and it
is part of Accounting in every package that has Accounting. If your package doesn't include it,
the page and the list tab stay where they are and say so in place, naming the packages that
include it — Numo9 never sends you somewhere else instead.

## Creating a credit note

There are two ways in:

- **Credit this invoice** — open an approved invoice (*Approved*, *Sent*, *Partially paid* or
  *Paid*) and choose **Credit this invoice**. Numo9 makes a draft credit note for the same
  customer with the invoice's **current lines**: when the invoice was revised, the lines of its
  latest revision, not the first version. Its reference is the invoice number, and it is linked to
  the invoice (**Credits invoice INV-…** in its header). Remove or change the lines you don't
  credit.
- **New credit note** — from **Sales → Invoices** (`/o/<org>/sales/invoices`), for a credit not
  tied to one invoice.

The fields are the invoice's: **Customer**, **Credit note date**, **Reference**, **Amounts are**
(tax exclusive, inclusive or no tax), the **lines** — description, quantity, unit price, discount,
account and tax code, on the same grid as invoices — and **Notes to the customer**. The totals
show the tax per component, as on an invoice.

**Save draft** keeps it to finish later; **Delete draft** removes a draft.

## Approving

**Approve** numbers the credit note (`CN-0001`, `CN-0002`… — the numbering of
**Settings → Numbering**) and posts it:

| Account                                         | Debit | Credit |
|-------------------------------------------------|-------|--------|
| Each line's revenue account                     | ✓     |        |
| Each tax control account (GST/HST, PST, QST)    | ✓     |        |
| Accounts receivable, with the customer          |       | ✓      |

The tax is reversed in the **period of the credit note's date** — not the invoice's. The period
ribbon above the credit note shows what that date falls in: an open period, the sales (AR) lock
date, and the GST/HST filing period.

- A date on or before the sales lock date is refused, naming the lock date.
- A date in a GST/HST (or QST) period that is already **filed** is refused, naming the period.
  Choose **Approve as a late adjustment** to keep the date anyway: the credit note posts on its
  date and its tax goes on the next return you file (the same rule as revising an invoice in a
  filed period).

An approved credit note can't be edited. It shows **Left to use** — its total less what was
applied and refunded — and its **PDF** (the red "Credit note" title, the invoice it credits, the
tax per component and the credit remaining).

## Applying a credit note to invoices

The **Apply to invoices** panel lists the customer's invoices awaiting payment in the credit
note's currency, oldest due first, with what each still owes (its current revision's total, less
payments and credits already applied). Type the amount to take off each invoice — one credit note
can be split over several invoices in one go — and choose **Apply**. Numo9 checks, before and when
it saves:

- no invoice gets more than its amount due;
- the total is no more than what the credit note has left.

If either is broken nothing is applied. Each invoice's amount due goes down (it becomes *Partially
paid* or *Paid*) and the credit note becomes *Partially applied* or *Applied*. Applying moves
nothing in the general ledger: the credit note already reduced Accounts receivable for the
customer when it was approved.

A credit note larger than the invoice it credits is fine: apply what the invoice owes, then apply
the rest to other invoices or refund it.

## Refunding a credit note

When you pay the credit back to the customer, use **Refund to the customer**: the bank account it
is **Paid from**, the **Refund date** (not before the credit note's date), the **Amount** (at most
what is left) and a **Reference** (cheque number, e-Transfer…). Numo9 posts **debit Accounts
receivable** (the customer's credit) / **credit the bank account**. The bank's and the sales lock
dates apply.

## The Credit notes tab

**Sales → Invoices** has a **Credit notes** tab beside the invoice status tabs. Its count is the
number of credit notes it lists; the search box (number, reference, customer, amount) filters the
credit notes too. `/o/<org>/sales/invoices?tab=credit_notes` opens the list on that tab.

## Permissions

Credit notes use the invoices' permissions: *See invoices, their PDF and emails* to look, *Create
and edit draft invoices* to enter, edit and apply credit notes, and *Approve, post and void
invoices* to approve one or record a refund (both post to the ledger).

## For developers

The API is `/api/v1/o/<org>/credit-notes` (list, create, `from-invoice`, detail, `preview`,
`approve`, `invoices`, `apply`, `refund`, `pdf`), feature keys `accounting.credit_notes.read` /
`.write`. A package without credit notes answers **402** `entitlement.feature_not_in_package` with
the feature, the product and the packages that include it — on every route, never a redirect
(gap-14).

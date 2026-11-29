# Early-payment discounts

Terms like **2/10 net 30** — 2 % off when the document is paid within 10 days, otherwise the full
amount within 30 — work on both sides: suppliers' bills and your invoices.

## Setting up the terms

A payment term of the organisation's payment terms list (every organisation starts with *2/10 net
30*) has:

- **Discount %** and **discount if paid within (days)** — the window runs from the document date
  to that many days later (never past the due date), in the organisation's time zone: a payment
  dated on the last day — even at 23:59 — is inside it;
- **Discount is a percent of** — the document total (with tax, the default) or the amount before
  tax;
- **Discount reduces the sales tax** (off by default) — see *Tax treatment* below.

Pick the term on the supplier or customer (their default terms) or on the bill or invoice.

## What you see

- A bill or invoice still in its window says **"Pay $1,107.40 by 25 Jun 2026 to save $22.60."**
  with a countdown chip (**2 days left**, **Last day**).
- The **invoice PDF** prints the same line under the totals, and the payment advice gives the
  discounted amount, while the window is open.
- The **batch builder** marks bills with an open discount (**Save …** and the countdown) and the
  chip **Discount ends soon** lists those ending within 3 days.
- The **payments received** screen marks open invoices still in their window: "Save $22.60 if
  $1,107.40 is paid now".

## When a payment is recorded

The discount is applied **automatically** when the payment's date is inside the window:

- **Bills** (a batch, a single payment or a bank line matched on the reconcile screen): the payment
  settles the cash paid **plus** the discount — **debit Accounts payable** by both, **credit the
  bank** by the cash and **credit Purchase discounts received** by the discount.
- **Invoices** (payments received): the allocation settles the cash plus the discount — **credit
  Accounts receivable** by both, **debit the bank** by the cash and **debit Sales discounts given**
  by the discount. Auto-allocation knows the discounted balance: a payment of $1,218.14 for two
  discounted invoices pays both in full.

A payment **after the window** takes no discount. A **part payment** inside the window earns its
share: the discount × what is paid ÷ the discounted total, and the payment that clears the
discounted balance takes exactly what is left, so the discounts of a document add up to its full
discount.

## Overriding the discount on a bill payment

Before a bill payment posts, you can **apply** the discount (the supplier accepted a late
discounted payment — the term's discount, or an amount you give) or **skip** it (you agreed to pay
in full). A **reason is required**, and the change is recorded in the audit log with the discount
before and after (`discount_override` `apply` / `skip` and `discount_reason` on a batch's payment).
A posted payment can't be changed: void it and pay again.

To undo a discounted payment received, **delete (void) the payment** — removing just the
allocation is refused, because the discount was posted with the payment.

## Tax treatment

An early-payment discount reduces the price. With **Discount reduces the sales tax** on, the share
of the discount that is tax is posted to the tax accounts: on bills, the GST/HST and QST input tax
credits fall (a $2.26 discount on a $113.00 Ontario bill: $0.26 off the ITC, $2.00 to Purchase
discounts received); on invoices, the GST/HST, QST or PST charged falls. With it off, the whole
discount goes to the discount account and the tax stays as invoiced. Confirm the treatment with
your accountant — it usually follows whether the supplier issues a credit note for the discount.

## Discounts captured and missed

- **Purchases overview → Missed early-payment discounts** — what was missed in the last 90 days
  (bills whose window ended unpaid, or paid late or only partly in time), the five largest, and
  what was captured.
- The report endpoints `GET /api/v1/o/<org>/documents/purchases/early-payment-discounts` and
  `…/documents/sales/early-payment-discounts` (`date_from`, `date_to`; this month by default) give
  the captured and missed totals and every document — the card's figure is the report's.

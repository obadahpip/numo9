# Recurring bills and supplier credits

Two purchase documents work the way their sales counterparts do: a **recurring bill** is the
recurring invoice of the supplier side (rent, a lease, a subscription you pay), and a **supplier
credit** is the credit note a supplier sends you (a return, an overcharge). If you know recurring
invoices and credit notes, you already know these screens.

## Recurring bills

Open **Purchases → Recurring bills** (`/o/<org>/purchases/recurring-bills`) and choose **New
recurring bill**. The editor is the bill editor's header and lines, then the same schedule panel as
a recurring invoice.

- **Name** — for you only (the list and the notifications use it).
- **Supplier**, **Reference**, **Amounts are** and the **lines** — the same grid as a bill:
  description, quantity, unit cost, discount, account and tax code.
- **Supplier invoice number** — a *pattern* for the supplier's invoice number of each bill.
  Numo9 refuses two bills of one supplier with the same supplier invoice number, so put a
  placeholder in it: `RENT-{{month}}-{{year}}` gives `RENT-October-2026`, `RENT-November-2026`…
  When the number is already used (a pattern without a placeholder, or a bill you entered by hand),
  `-2`, `-3`… is added. Leave it empty if the supplier's invoices have no number you track.
- **Placeholders** — `{{month}}`, `{{year}}`, `{{period_start}}`, `{{period_end}}` in the supplier
  invoice number, the reference, the notes and the line descriptions are filled in on each bill, in
  the organisation's language. A name Numo9 doesn't know is refused in the supplier invoice number
  and flagged elsewhere.
- **Schedule** — repeat every N weeks, months, quarters or years from **First bill on**, optionally
  up to **Last bill by**; the panel lists the next 6 bill dates. Each bill is due by the supplier's
  payment terms (or the organisation's default purchase terms).
- **On each date**:
  - *Save as a draft* — the bill waits in Drafts for you to check and approve;
  - *Approve* — the bill is approved and posted as you would approve it. Choosing it needs the
    right to approve bills. When an approval routing rule or your approval limit stops it, the bill
    goes to *Awaiting approval* instead.

**Save** — changes apply to the next bills only. **Preview next bill** shows the next bill exactly
as it will be created, with its supplier invoice number. **Generated bills** lists every date with
the bill it created or why it was skipped. **Pause** / **Resume**, skipped dates (an AP or general
ledger lock date, a closed period, an archived supplier) and the end of a schedule work as for
[recurring invoices](recurring-invoices.md).

## Supplier credits

Open **Purchases → Supplier credits** (`/o/<org>/purchases/supplier-credits`) and choose **New
supplier credit**.

- **Supplier**, **Date**, **Supplier's credit note number**, **Reference** and the **lines** — the
  bill's grid: put each line on the account and tax code of what is credited.
- **Save draft** keeps it to finish later; **Approve** posts it: **debit Accounts payable** (the
  supplier), **credit** each line's expense or asset account, and **credit the input tax credits**
  claimed on it — the ITC is reversed in the GST/HST period of the credit's date. Only the
  claimable part is reversed (meals at 50 %, nothing when you weren't registered on the date).

### Applying a credit to bills

An approved credit shows **Left to use** and the **Apply to bills** panel: the supplier's bills
awaiting payment, oldest due first, with what each still owes. Type the amount to take off each
bill — you can split one credit over several bills — and choose **Apply**. Numo9 checks, before
and when it saves:

- no bill gets more than its amount due;
- the total is no more than what the credit has left.

Each bill's amount due goes down (it becomes *Partially paid* or *Paid*) and the credit becomes
*Partially applied* or *Applied*. Applying moves nothing in the general ledger — the credit already
reduced Accounts payable for the supplier. A bill with a credit applied can't be voided.

### Refunds

When the supplier pays the credit back, use **Record a refund**: the bank account it was
**Received into**, the date, the amount (at most what is left) and a reference. Numo9 posts
**debit the bank account / credit Accounts payable** for the supplier.

## Permissions

Recurring bills and supplier credits use the bills' permissions: *See supplier bills* to look,
*Enter, edit and void supplier bills* to set up templates, enter credits and apply them, and
*Approve supplier bills* to approve a credit, record a refund or set up a template that approves
its bills.

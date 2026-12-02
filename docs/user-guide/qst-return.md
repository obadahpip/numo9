# Preparing and filing your QST return

A business registered for the Québec sales tax (QST) files a QST return with Revenu Québec for
each QST filing period, in addition to its GST/HST return. Numo9 prepares the QST part of
Revenu Québec's return (*FPZ-500, GST/HST and QST return*) from the posted documents and
journals, on the same screens and with the same steps as the
[GST/HST return](gst-hst-return.md): prepare, review, mark as filed, amend.

Open **Tax → QST returns** (`/o/<organisation>/tax/returns/qst`), or follow **QST returns** on the
GST/HST returns page. The link appears only for an organisation with a QST registration
(**Settings → Tax → Registrations**); outside Quebec there is nothing to see. The page is part of
every package that includes Tax, and uses the same permissions as the GST/HST return:

| To… | You need |
|---|---|
| See returns, their lines and documents | `tax.returns.view` |
| Prepare and recalculate a return | `tax.returns.prepare` |
| Review, mark as filed and amend | `tax.returns.file` |

## The QST has its own filing frequency

The QST registration has its own filing periods, independent of the GST/HST ones: a monthly
QST filer can file the GST/HST quarterly. A QST registration that starts mid-year starts with a
short (stub) period; stopping and restarting it never changes the GST/HST periods. QST due dates
move to the next business day after federal and Quebec holidays (such as the Fête nationale).

**GST/HST and QST side by side** (`/o/<organisation>/tax/returns/combined`) shows both
registrations for a year, each with its own periods, the status of each return and its net tax.

## 1. Prepare

Choose **Prepare return** on a QST period. Numo9 calculates the lines from the books (on the
organisation's accrual or cash basis) and opens the worksheet:

| Line | What Numo9 puts there |
|---|---|
| 101 | Supplies subject to QST: taxable sales that carry QST and zero-rated sales (net). An HST sale to another province, a GST-only line and an exempt sale are not on it |
| 203 | QST collected or collectible (credit notes and reversals reduce it) |
| 204 / 207 | Late adjustments carried in from a filed QST period, plus what you type (for example a bad debt written off on 207) |
| 206 | The input tax refunds (ITRs) you can claim — restricted ITRs, such as 50 % of meals, are reduced |
| 205, 208, 209, 212, 213 | Revenu Québec's totals (209 is the net QST) |
| 210, 211 | What you type: instalments, rebates |
| 214 / 215 | The refund claimed, or the payment |

Select an amount on lines 101, 203, 204, 206 or 207 to see **the documents behind it**: their
amounts add up to the line. Type amounts on lines 204, 207, 210 and 211, then **Save amounts**.

The worksheet names the edition of the form its lines come from (*Form FPZ-500 (FPZ-500-V)*).
The lines are data, not code: when Revenu Québec publishes a new edition, it is added with the
date it takes effect, and each period uses the edition in force on its last day. *Edition not
confirmed yet* means the line set still awaits the sign-off of the client's accountant
([line mapping](../specs/qst-return-line-mapping.md)).

## 2. Ready to file

Before you file, the **Ready to file** panel lists what still stands in the way:

- **Blockers** — bank statement lines of the period not coded, draft or unapproved invoices and
  bills dated in the period, open critical exceptions, and a return that doesn't tie to the
  **QST payable** and **QST receivable (ITRs)** accounts (a journal posted straight to QST
  payable is the usual cause; the tie-out names it);
- **Warnings** — books changed since the return was calculated (recalculate it), earlier periods
  not filed yet, open exception warnings.

Each item links to where it is fixed.

## 3. Review and mark as filed

Someone other than the preparer chooses **Mark as reviewed** (or **Send back** with a reason).
File the return with Revenu Québec (My Account for businesses, or your representative's
access), then choose **Mark as filed** and enter the **confirmation number** and the day you filed.
From then on:

- the QST period shows a lock; the GST/HST periods are not affected by filing the QST return;
- a document dated in the filed QST period is refused, unless it is posted as a **late
  adjustment**: its QST is then reported on the next open QST period's line 204 (more tax) or 207
  (less tax) and listed on that return. Its GST/HST, when the GST/HST period is still open, is
  ordinary tax of that period;
- an invoice revised after the period is filed works the same way: saved as a late adjustment,
  the reversal goes on line 207 and the revised invoice's QST on line 204 of the next open period.

## Amending a filed return

Choose **Amend**, say why, recalculate, review and mark version 2 as filed with its own
confirmation number. The filed version stays and is marked *Amended*. A late adjustment already
reported on a later return is not counted again.

## Exports

**PDF**, **CSV** and **XLSX** show exactly the lines on the screen: the PDF with the QST
registration number, the form edition, the period and, once filed, the confirmation number; the
CSV and XLSX list the lines, labels and amounts to key into Revenu Québec's return. In French they
use Revenu Québec's labels (*TVQ perçue ou à percevoir*, *Remboursements de la taxe sur les
intrants (RTI)*, *Taxe nette (TVQ)*).

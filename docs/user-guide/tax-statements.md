# Statements for tax purposes — accountant guide

The **income statement for tax purposes** and the **balance sheet for tax purposes** show the
corporation's year as the tax rules see it: capital cost allowance (CCA) instead of book
amortization, non-deductible amounts removed, capital assets at their undepreciated capital cost
(UCC) — and the **income tax** worked out by the corporate tax computation. Open them from
**Reports → Income statement for tax purposes** / **Balance sheet for tax purposes**
(`/o/<org>/reports/tax-statements/income-statement/<tax year>`). They carry the **Tax book**
label and border.

!!! warning "Software, not tax advice"
    The income tax comes from the [corporate tax computation](corporate-tax.md). Until an
    accountant confirms it, the line reads **Income tax — draft estimate**. Numo9 supplies
    software; it does not give tax advice.

The statements are part of the **Tax** product (`tax.corporate.read`); you need **See the
corporate tax computation…** (`tax.corporate.view`).

## Terms (English / French)

| Term | French |
|---|---|
| Income statement for tax purposes | État des résultats aux fins de l'impôt |
| Balance sheet for tax purposes | Bilan aux fins de l'impôt |
| Net income for tax | Revenu net aux fins de l'impôt |
| Capital cost allowance (CCA) | Déduction pour amortissement (DPA) |
| Undepreciated capital cost (UCC) | Fraction non amortie du coût en capital (FNACC) |
| Current income tax payable | Impôt sur le revenu exigible |
| Non-capital losses carried forward | Pertes autres qu'en capital reportées |

## Choosing the year and the view

- **Tax year** — named by the calendar year it ends in; *Previous year* / *Next year* move
  between years. A short first year shows its own dates and days.
- **Tax** — the tax book alone. **Side by side** — three columns, **Accounting · Adjustments ·
  Tax**: every line reconciles (accounting + adjustments = tax), and the screen says so.
- **Export PDF / XLSX** — exactly what the view shows (Letter, the legal name on top); side by
  side, each line's explanations are printed under it.

## Reading the income statement

1. The tax book's revenue and expenses: book amortization shows 0.00, **CCA** appears once the
   claim is posted (CCA schedule), half of meals and entertainment is removed, fines and
   penalties are removed.
2. **Income taxes recorded in the books** (side by side): the provision the accounting book holds
   is added back — as on Schedule 1, line 101.
3. **Net income for tax** — the same figure as step 3 of the corporate tax computation once the
   CCA claim is posted.
4. **Income tax (computed)** — federal + provincial from the confirmed computation. Click **ⓘ**
   for the summary (net income for tax, losses applied, taxable income, federal small business /
   general, each province, total, instalments paid, balance owing and its due date) and the link
   to the computation.
5. **Net income after tax**.

Side by side, a line with an adjustment has a ▸ button: it opens one row per reason — the
Schedule 1 category and line number, a plain-language sentence ("Amortization in the books isn't
deductible for tax — it is added back, and tax uses capital cost allowance (CCA) instead"), the
amount and links to the journals behind it.

## Reading the balance sheet

- **Capital assets at UCC** — one line per CCA class at its closing UCC (Schedule 8). If the tax
  book carries capital assets no CCA class holds (land, goodwill, an opening UCC entered without
  its ledger, a claim not posted yet), the line **Carrying amount not in a CCA pool** shows it and
  a warning links to the CCA schedule; the **Capital assets — book value to UCC** panel explains
  the difference.
- **Current income tax payable** — the income tax payable account plus the year's income tax
  (and earlier years' provisions), less the instalments posted to that account. The computation's
  *balance owing* only matches it when the instalments are posted there.
- **Current year earnings after tax** and **Retained earnings** are after income tax, so the
  statement balances.
- **Non-capital losses carried forward** — each loss year: created, applied as at the year end,
  remaining and the year it expires; the total available next year.

## Banners

| Banner | What to do |
|---|---|
| Out of date — entries were posted after the corporate tax was computed | Recompute (and reconfirm) in Corporate tax; until then the confirmed figure stays on the line |
| Draft estimate | Confirm the computation in Corporate tax |
| No corporate tax computation yet | Compute it; the income tax line shows 0.00 meanwhile |
| No CCA claimed yet | Amortization is added back and CCA is 0.00 — claim and post CCA on the CCA schedule |
| Carrying amount not in a CCA pool | Review the CCA schedule and the capital asset accounts |
| Loss year | Income tax is 0.00; the loss is in the carry-forward disclosure |
| A line doesn't reconcile | The two books drifted: open the book reconciliation |

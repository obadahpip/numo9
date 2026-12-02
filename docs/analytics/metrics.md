# Analytics metric definitions

H-09-T02 · Deliverable H-09 (Best-selling SKU rankings) — the definitions every inventory
analytics figure uses (H-09 rankings, and later H-10 … H-13). They are written so that the figures
**tie to the sales and COGS postings** of a period (Project_Phases.md, Phase 2 acceptance).

!!! warning "Sign-off by accountant pending"
    These definitions are Numo9's proposal. They are binding for the code until the client's
    accountant signs them off (H-09-T02 acceptance: "signed off by accountant"). Any change after
    sign-off changes only the fact builder (`numo9.inventory.analytics_facts`), never the
    ranking screens.

## Source of every figure: `SalesItemFact`

Figures are read from the `SalesItemFact` snapshot (one row per sales document line with an item,
per organisation), not from the documents directly. A row has the organisation, the **date**, the
item, the location the stock left from (tracked items), the customer, the item's category, the
customer's price list, the item type, `qty_base`, `revenue_base`, `cogs_base` and the document
references (document type, document, revision, line, number). Rows are rebuilt:

- **incrementally** when an invoice is approved, revised or voided and when a credit note is
  approved (in the same transaction as the posting);
- **in full** every night (an idempotent rebuild per organisation) and on demand (Refresh);
- the time of the last build is the figure's **"as of"** timestamp.

## Which documents count

| Document | Counts | Date of the row |
|---|---|---|
| Invoice, posted (approved, sent, partially paid, paid) | Lines of the **current revision** only (D-03b) — superseded revisions never count | The invoice date of the current revision |
| Invoice, void | Its current revision on its date **and** the same figures negated on the void date (the void journal's date) — they net to zero when both dates are in the period | Invoice date / void date |
| Credit note, approved (approved, partially applied, applied) | Every line with an item, **negative** | The credit note's own date |
| Cost correction of a sales movement (H-05 recalculation, back-order fill) | COGS only (quantity 0, revenue 0) | The correction's date |
| Drafts, invoices awaiting approval, opening-balance invoices (C-05) | Never (they post no sales) | — |

Lines **without an item** (free-text lines) are not ranked. They still post revenue; the tie-out
reports them as "revenue not attributed to an item".

## Quantity

`qty_base` = the line's quantity in the item's **base unit** (H-02 `base_qty`; the entered quantity
when the line has no unit conversion). Credit-note lines with an item reduce quantity by their base
quantity whether or not the goods come back to stock (a credit note that only reduces the price
should be entered without a quantity change on the item — see the owner guide).

## Net revenue

`revenue_base` = the line's **net** amount — quantity × unit price, **after the line discount and
the line's share of the document discount** (D-01-T05 pro-rata allocation), **excluding sales tax**
— converted to the organisation's base currency **at the document's exchange rate** (R-02:
`round(net × rate, 2)`, half to even, line by line — exactly the amount the revenue line of the
journal carries). Credit notes are negative.

## COGS (cost of goods sold)

`cogs_base` = the cost of the stock the line issued, from the **posted stock movements** (H-04 / H-05):

- invoice line: − Σ total cost of the live (not reversed) issue movements of the current revision
  for that line (movement source `sales.invoice_revision`, source line = the invoice line);
- credit-note line returned to stock: − the total cost of the return movement (stock back at the
  cost the invoice issued it at) — negative COGS; a credit-note line that does not return stock
  has no COGS;
- cost correction: − the correction's total cost, on its own date.

Services and untracked goods never move stock, so their COGS is 0 and their margin is **n/a**.
Landed cost allocated to stock already sold (H-05) goes to COGS in the general ledger but is not
attributed to an item sale; the tie-out shows it as "COGS not attributed to an item".

## Gross margin

- **Margin $** = net revenue − COGS.
- **Margin %** = margin $ ÷ net revenue × 100, one decimal; **n/a** when net revenue is 0.
- Items whose type is service or untracked goods (they carry no cost) show margin **n/a** and are
  left out of the margin rankings; they rank by quantity and revenue.
- A negative margin is shown with a minus sign.

## Rankings

- Rank 1 = the highest value of the chosen metric (quantity, revenue, margin $ or margin %) over
  the period; ties share the rank's order by item code (SQL `ROW_NUMBER()` over the metric
  descending, then the item code).
- **Comparison period** = the period of the same number of days just before the chosen period.
  **Rank movement** = previous rank − current rank (positive = moved up); "new" when the item had
  no rows in the comparison period.
- **ABC classes** by share of **net revenue**, cumulative in revenue rank order: an item is **A**
  while the cumulative share before it is under the A threshold (80 % by default), **B** while it
  is under A + B (80 + 15 %), otherwise **C**. Items with zero or negative revenue are C. The
  thresholds are an organisation setting.

## Tie-out (data validation)

For any period, Σ `revenue_base` of the facts + revenue of lines without an item = the net credit
to revenue accounts of the sales journals (invoices, their revisions and reversals, voids, credit
notes) dated in the period; Σ `cogs_base` = the net debit to the COGS accounts of the stock
journals of those documents and of their cost corrections. The fact builder's integration test
proves this on a fixture period with revisions crossing the period boundary, a void and a credit
note (`tests/test_inventory_analytics_facts.py`).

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

## Stock-movement analysis (H-10)

H-10-T12 · Deliverable H-10 (Stock-movement analysis) — the glossary of the **Movement & cover**
screen (`/inventory/analytics/movement`), its export and its classes. Same sign-off status as
above (accountant sign-off pending). The fixtures `tests/fixtures/inventory/movement/*.yaml` work
every figure below by hand on known movements, and `tests/test_inventory_movement_fixtures.py`
reproduces them through the real services.

### Sources

- **Sales**: the `SalesItemFact` snapshot above — the net quantity sold per day: invoice rows of
  current revisions, void rows (negative), credit-note rows (negative). So every figure is **net
  of returns**. A credit-note row without a location (goods not back in stock) counts at the
  organisation's default location (left out when the organisation has none). COGS: `cogs_base`.
- **Stock**: the **daily stock snapshots** (`StockDailySnapshot`, below) — the closing on hand and
  value of every tracked item × location per day.
- **Receipts**: the stock movements of type receipt, assembly receipt and transfer in (net of
  their reversals). A credit-note return is a positive *issue* (H-04), not a receipt.

### Daily stock snapshot

The closing **on hand** of an item at a location on a day is the sum of the quantities of its stock
movements dated **on or before** that day; its **value** is the sum of their total costs
(revaluations included) — exactly the as-of on hand (H-03) and the inventory valuation report
(H-07). A day without a row means 0. Snapshots are built nightly (through the organisation's
yesterday, the last 7 days rebuilt), on demand for the window being analysed, after any
back-dated movement (it marks the days from its date for a rebuild) and for the past with
`manage.py backfill_stock_snapshots`. Retention: daily rows for 3 years, month-end rows beyond.

### Window and history

| Term | Definition |
|---|---|
| **Window** | The last 30, 90, 180 or 365 days ending on the analysis date, both included (default: the organisation's setting, 90). A short window follows recent demand; a long one smooths seasons — seasonal items read best over 365 days. |
| **History start** | The pair's first stock movement or sale. |
| **Insufficient history** | The history starts inside the window. Only the days from the history start count ("New: n days of history"). |
| **Stock-out day** | A day (from the history start) whose closing on hand is 0 or less **and** with no sale. A day that sold out is not a stock-out day. |
| **Days counted** | The days from the history start to the analysis date; with **Exclude stock-out days**, minus the stock-out days. |

### Metrics

| Metric | Definition | Rounding / undefined |
|---|---|---|
| **Velocity** | Σ net quantity sold ÷ days counted (average units per day) | 4 decimals, half up; 0 without days counted |
| **σ (standard deviation)** | Sample standard deviation (spreadsheet `STDEV.S`) of the daily net quantity over the days counted; days without a sale count as 0 | 4 decimals; 0 with fewer than 2 days |
| **On hand** | The closing snapshot of the analysis date (negative = back-order) | — |
| **Days of cover** | On hand ÷ velocity = on hand × days counted ÷ Σ net quantity | 1 decimal; **0** with nothing on hand or a back-order; **none — "No recent sales"** when the net quantity sold is 0 or less while stock is on hand |
| **Last sale** | The latest date with an invoice row of the pair (any time up to the analysis date) | "Never" |
| **Last receipt** | The latest receipt, assembly receipt or transfer in with a positive quantity | "Never" |
| **Sell-through %** | Σ net quantity ÷ (opening on hand + received) × 100; opening = the closing snapshot of the day before the window, received = receipts in the window | 1 decimal; none when opening + received is 0 or less |
| **Average inventory value** | Σ daily snapshot values ÷ days of history in the window (a day without a row is 0) — always every day, even with stock-out days excluded | 2 decimals |
| **COGS** | Σ `cogs_base` of the pair's facts in the window (cost corrections included) | 2 decimals |
| **Turnover** | COGS ÷ average inventory value — over the window, **not annualised** | 2 decimals; none when the average value is 0 or less |
| **DIO (days inventory outstanding)** | Average inventory value ÷ COGS × days of history | 1 decimal; none when COGS is 0 or less |

### Classes

With the organisation's thresholds (Inventory settings › Analytics; defaults in brackets):

| Class | Rule |
|---|---|
| **Dead** | Stock on hand and **no sale for the dead threshold** (180 days): the days since the last sale — or, never sold, since the history start — reach it. Independent of the window. |
| **Slow** | Stock on hand, not dead, and **cover above the slow threshold** (180 days) or no recent sales in the window. |
| **Fast** | Selling (net quantity sold > 0) with **cover at most the fast threshold** (30 days); an item sold out or on back-order while selling is Fast (cover 0). |
| **Normal** | Everything else, including a pair with no stock and no sales in the window. |

The **cover chip** repeats the thresholds as a traffic light that always carries words or a number:
green up to the fast threshold, amber up to the slow threshold, red above it or "No recent sales";
neutral for "Out of stock" and "Back-order". Thresholds: 1 to 3,650 days, fast below slow; every
change is audited.

### Actions

- **Write-down draft**: one **draft** stock adjustment per location with the system reason
  *Write-down*, a negative line per item — the whole quantity on hand (or the quantity typed);
  nothing posts until someone reviews and posts the draft (H-04). The dialog's value is an
  estimate (quantity × the average unit value at the location); the posted value is the costing
  method's.
- **Markdown scenario**: hands the items to price scenarios (H-12-T09): a draft scenario holding
  each item once, −20 % ending in .99 by default, opened from the notice; nothing is applied
  ([Margins and price scenarios](../user-guide/pricing.md)). Should price scenarios be unavailable
  the action is shown disabled with its reason and the API answers 409
  (`inventory.analytics.markdown_unavailable`).

## Margins and contribution margin (H-12)

Gross profit, GM %, the variable costs beyond COGS, contribution margin (CM = revenue − COGS −
other variable costs), CM % and CM per unit — and the price scenarios built on them — are defined
in [Margins and price scenarios](../user-guide/pricing.md). They read the same `SalesItemFact`
snapshot as the rankings above; CM, CM % and GM % come from the Formula Registry keys
`inventory.contribution_margin`, `inventory.cm_ratio` and `inventory.gross_margin_pct`.

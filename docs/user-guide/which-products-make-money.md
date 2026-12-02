# Which products make money?

*For owners and managers (H-09, Inventory analytics). Beyond Xero, which only has a "Sales by
item" report: Numo9 ranks your items by quantity, revenue **and margin**, compares them with the
period before, sorts them into ABC classes and lets you export the exact lines behind every
figure (EXTRA X11).*

Best sellers answers three questions: what sells the most, what brings in the most money, and —
the one that matters — what actually **makes** money once the cost of the goods is taken off.

## Open it — Inventory › Best sellers

Its address is `/o/<organisation>/inventory/analytics/best-sellers` (the short addresses
`/o/<organisation>/best-sellers` and `/o/<organisation>/sales-by-item` lead there too). It needs
the Inventory product (inventory analytics) and the permission *See inventory analytics*, which
every role that can see inventory has.

## Choose what to rank

| Control | What it does |
|---|---|
| **Rank by** | **Quantity** (in each item's base unit), **Revenue** (net, before tax), **Margin $** (revenue − cost of goods sold) or **Margin %** (margin ÷ revenue). |
| **Period** | This month, last month, this quarter (the default), last quarter, year to date (your fiscal year), last 90 days, last 12 months, or a custom range. |
| **Show** | The top 10, 25 or 50 — or the bottom 10 or 25, to find what doesn't sell or loses money. |
| **Filters** | Item type, category (sub-categories included), location, customer and the customer's price list. |
| **Chart / Table** | A horizontal bar chart, or the table on its own. The table is always there under the chart with every figure. |

## Read the figures

- **Rank and change** — each item's rank, and how it moved compared with the period of the same
  length just before: **▲ 2** up two places, **▼ 4** down four, **=** the same, **new** if it
  didn't sell before.
- **Revenue** is what you invoiced for the item after line and document discounts, without sales
  tax, in Canadian dollars (foreign-currency invoices at their own exchange rate).
- **COGS** comes from the stock that left: the cost your costing method gave each sale.
- **Margin "n/a"** — services and untracked goods carry no cost, so their margin can't be known.
  They still rank by quantity and revenue, but not by margin.
- A **negative margin** (shown with a minus sign) means the item sold for less than it cost.
- **ABC classes** sort the items by their share of revenue: **A** — the few items that bring in
  the first 80 % of your revenue; **B** — the next 15 %; **C** — the long tail (5 %). An owner can
  change the thresholds (*Change the inventory analytics settings*).

## What counts — and what doesn't

- **Only the current version of an invoice counts.** When you revise invoice 101 into 101-1, the
  figures follow 101-1 — never both. If the revision moves the invoice to another month, it moves
  there in the rankings too.
- **Credit notes** reduce quantity, revenue and (when the goods come back to stock) COGS **on the
  credit note's own date**. To give a price reduction without taking goods back, enter the
  credit note without returning the stock.
- A **voided invoice** counts on its date and comes off again on the void date.
- Drafts and invoices awaiting approval don't count until they are approved.
- Lines without an item (free-text lines) are not ranked.

The exact definitions are in [Analytics metric definitions](../analytics/metrics.md) (their
sign-off by the accountant is pending).

## Check any figure

- Click a bar or an item to see **the invoice and credit-note lines behind it**: date, document
  (opens it), customer, quantity, revenue and COGS. Their total is the figure you clicked.
- **Export CSV** or **Export XLSX** downloads the lines behind the items shown. Add them up and you
  get the screen's figures — nothing is estimated.
- For your accountant: for any period, the revenue and COGS of the best sellers tie to the sales
  and cost-of-sales postings in the general ledger.

## How fresh are the figures?

The top of the screen says **"As of …"**: when the figures were last rebuilt in full. Numo9
rebuilds them every night, and updates them as soon as an invoice is approved, revised or voided
or a credit note is approved. **Refresh** rebuilds them now (for a large organisation it runs in
the background — follow it in the job tray). Cost corrections made later (a back-dated receipt
recalculating costs) reach the figures at the next rebuild.

## Elsewhere

- **The item's Analytics tab** (Inventory › Items › an item › Analytics): its rank by revenue,
  quantity and margin over the last 90 days, its ABC class and a 12-month revenue trend (with a
  table view).
- **Dashboard widget "Top 5 items by margin"**: add it from the widget library on your home
  dashboard; it shows this month's five items with the most margin and links here.

## Using it well

1. Look at **Margin $** first — big sellers with thin margins are where price changes pay most.
2. Switch to **Bottom 10 by margin** to find items that lose money: check their price list, cost
   and discounts.
3. Keep the **A** items in stock (set their reorder points, see *Reorder points, suggestions and
   stock takes*); review the **C** items before reordering.
4. Compare **this quarter** with **last quarter**: the ▲ / ▼ arrows show what is gaining or fading.

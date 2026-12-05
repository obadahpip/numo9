# Reorder points, suggestions and stock takes

*For owners, purchasing and warehouse staff (H-07). Closes Xero gap #18 (no reorder level, only
basic item reports) and adds a mobile stock take (EXTRA X3) and grouped suggestions (EXTRA X4).*

Numo9 tells you when a tracked item runs low at a location, suggests how much to order and from
whom, turns the suggestions into draft purchase orders, counts your stock with a phone, and
reports what you hold — valued and tied to the general ledger.

## Reorder points — Items › Stock › Reorder

Each tracked item has one rule per location:

| Field | Meaning |
|---|---|
| **Reorder point** | Numo9 alerts you when the quantity falls **below** it. **0 = no alerts.** |
| **Reorder qty** | How much to order each time. |
| **Max level** | Optional: order up to this level instead, less what is on hand and on order. |
| **Use EOQ** | Order the economic order quantity — see [EOQ: how much to order and when](eoq.md). When the EOQ can't be worked out the reorder qty is used and the suggestion says why. |
| **Alert on** | **On hand** (default) or **Available** (on hand − reserved). |

Leave a row empty to have no rule at that location. **Save rules** saves every location at once;
every change is in the audit log (scope *Stock*).

## Low-stock alerts

- An alert opens as soon as a stock movement leaves the quantity below the reorder point — a sale,
  an adjustment, a transfer — once it is saved. There is **one open alert per item and location**:
  more sales below the point don't add alerts.
- The alert closes by itself when stock is back at or above the point (a receipt, a count), or when
  the rule's point is set to 0 or removed.
- Every night Numo9 checks every rule again (reserved quantities change without a movement) and
  sends **one digest** to the people who keep the books: "3 items are below their reorder point".
- The items list shows a red **Low stock** badge (with the number of locations), the item's Stock
  tab a chip per location.

## Reorder suggestions — Inventory › Reorder

Rows are grouped by the item's **preferred supplier**. For each rule below its point:

**Suggested = max(reorder qty or EOQ, max level − (on hand + on order))**, rounded up to whole
units (or the item's decimals) and then to a **multiple of the supplier's minimum order
quantity**. *On order* is what approved purchase orders still expect (receipts arrive at the
default location). When on hand + on order already reaches the point the row says **Covered by on
order**.

1. Filter by location, or show every rule.
2. Select rows (checkbox, or **Space** on a row). Change a quantity if you want. Items without a
   preferred supplier need one chosen (**Choose supplier**).
3. **Create draft POs** (or **p**): one draft purchase order per supplier, at the supplier's last
   cost (else the item's purchase price).
4. The review drawer lists the drafts with links to the PO editor; **Submit for approval** sends
   them through the usual purchase-order approval.

## Stock takes — Inventory › Stock takes

1. **New stock take** — choose the location; **blind count** (on by default) hides what the system
   expects until the count is submitted.
2. **Start count** — Numo9 takes a snapshot of every item, batch and serial number at the location.
   **Nothing is frozen**: you can keep selling and receiving.
3. **Count** — on a phone or a desktop. Scan or type an item code, SKU, barcode, batch or serial
   number: its line gets one more and is focused; use the large − / + buttons or type the quantity.
   **Add a found item** for something that wasn't expected. **Save counts** as you go;
   **Print count sheet** gives a Letter PDF to count on paper.
4. **Submit count** — uncounted lines must be counted, or tick *Count the rest as zero*. Numo9 shows
   for each line: snapshot, **moved since** the start (the sales and receipts during the count),
   **expected** = snapshot + moved, counted and the **variance** = counted − expected.
5. **Approve** — posts one stock adjustment with reason **Stock count** for the variances, with its
   journal (Inventory against the count reason's account). When *a different person approves stock
   takes* is on (the default), whoever counted or submitted can't approve it.

## Stock reports — Reports › Inventory

| Report | What it shows |
|---|---|
| **Inventory valuation** | Quantity, unit cost and value as at a date, by item, category or location, with the costing method. The footer shows the **GL inventory balance** and the **difference** — 0.00, *Ties to the GL*. A difference is a red warning: look for a manual journal to an inventory account. |
| **Stock movement summary** | Opening, receipts, issues, adjustments, transfers, assemblies and closing per item for a period. |
| **Stock movement detail** | Every movement of the period, by item, with its cost. |
| **Stock aging** | Stock on hand by age: 0–30, 31–90, 91–180, 181–365 and over 365 days (FIFO layers, or receipt dates under moving average). |

Inventory isn't book-specific: the reports have no book switch. **Export** gives the same rows as
PDF, XLSX (totals as formulas) or CSV.

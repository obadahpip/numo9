# Inventory costing: average, FIFO, landed cost and corrections

*For accountants and bookkeepers (H-05). Design: [ADR-0011](../adr/0011-inventory-costing-model.md).*

Numo9 values every tracked item's stock and its cost of goods sold (COGS) with the costing method
the organisation chooses. Each stock movement posts its journal when it happens, so the
**Inventory accounts always equal the stock valuation** (the tie-out `manage.py tieout_inventory`
and the exceptions rule `INVENTORY_GL_MISMATCH` check it).

## Choosing the method — Inventory › Settings › Costing

| Setting | What it does |
|---|---|
| **Moving average** (default) | Each receipt updates the item's average: (on hand × average + received × cost) ÷ new on hand. Sales, write-offs and transfers go out at the average. |
| **FIFO** | Each receipt is a cost layer; sales use the oldest layers first. An issue that crosses layers costs the sum of what it takes (the blended unit cost is shown). |
| **Cost each location separately** | Off: one cost per item across all locations — a transfer moves quantity, not value. On: each location has its own average / layers, and a transfer carries the source's cost to the destination. |
| **Effective from** | A change takes effect only on the **first day of a fiscal year**, and never on a date that already has stock movements. The card lists the dates you can choose; every change is in the audit log. |

At the change, each item's closing value under the old setting is its opening under the new one
(average → FIFO: one opening layer at the average; FIFO → average: layer values ÷ quantity).

## What each movement costs

- **Goods receipt** — the purchase order price per base unit, in Canadian dollars at the exchange
  rate of the receipt date (foreign-currency orders). **Bill without an order** — the line's cost
  at the bill's rate.
- **Sale (invoice), negative adjustment, transfer out** — the average, or the FIFO layers.
- **Positive adjustment** — its typed cost, else the average (FIFO: the last receipt's cost).
- **Credit-note return** — the cost the credited invoice issued it at.
- **Reversal** — exactly what the reversed movement cost, corrections included.

Amounts are rounded to the cent half up; the last unit of a layer or of the stock takes the value
that is left, so no cent is ever stranded.

## Cost corrections (never edits)

Posted movements are never changed. When a cost turns out different, Numo9 posts a **cost
correction**: a value-only line on the stock card ("Cost correction") linked to the movement it
corrects, with its own journal (Inventory against COGS — or the adjustment reason's account).

- **Selling more than is on hand** (when back-ordering is allowed): the missing units are costed
  at the last known cost. When the next receipt arrives, it covers them first and a correction
  posts the difference on the receipt's date.
- **Back-dated receipts or issues**: Numo9 replays the item's movements in date order and corrects
  every later movement whose cost changes. Long histories (over 2,000 later movements) are
  recalculated by a background job (see the job tray); until it finishes the totals still agree,
  only the split between Inventory and COGS waits.
- **Locked periods are never touched**: a correction of a movement in a locked or closed period is
  dated on the **first open date**, and its description says which date was locked.

## Landed cost — freight, duty, brokerage, insurance

On a posted bill, a cost line (no item) has **Allocate to receipts**:

1. Choose the goods receipts it belongs to (the supplier's come first).
2. Choose the basis: **by value** (default), **by quantity** or **by weight** (enter each
   receipt's weight).
3. Check the preview: each receipt's share — the **penny remainder goes to the largest line**, so
   the shares always add up to the line exactly — split into the part **still on hand**
   (→ Inventory, raising its cost) and the part **already sold** (→ COGS).
4. **Apply** posts one journal: Dr Inventory and Dr COGS, Cr the bill line's account.

Voiding the bill reverses its landed costs. A receipt whose goods are all sold takes the whole
amount to COGS.

## "Why this cost?"

Each stock-card row with a value has **Why this cost?**: the method in force, on hand and value
before the movement with the average's division (or the FIFO layers taken, oldest first), the
movement's quantity × unit cost, its corrections and its effective cost — the same figures the
ledger posted.

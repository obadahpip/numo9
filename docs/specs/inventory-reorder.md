# Inventory reorder and stock take — assumptions (H-07)

Status: **implemented on documented assumptions — `confirmed: false`.** The client has not yet
confirmed the points below; each is a setting or a small code path that changes without touching
the data model. Code: `backend/numo9/inventory/reorder.py`, `suggestions.py`, `purchase_drafts.py`,
`stocktake.py`.

## 1. EOQ (H-11 not built yet)

- A reorder rule can say **use EOQ**. The EOQ engine is H-11 (Formula Registry, client equation —
  Agreement 9.1(b)); until it exists `numo9.inventory.suggestions` has a pluggable provider
  (`set_eoq_provider`) whose default answers *no EOQ*.
- **Fallback:** a "use EOQ" rule then orders its **reorder quantity**; the suggestion carries
  `eoq_status = "unavailable"` and the screen shows "EOQ not available yet — reorder quantity
  used". When H-11 installs its provider, `eoq_status = "used"` and the EOQ replaces the reorder
  quantity in the formula below. `confirmed: false`.

## 2. Suggested quantity

- Suggested = max(reorder qty — or EOQ —, max level − (on hand + on order)) when the rule has a
  max level; the reorder qty / EOQ otherwise (the plan's formula, H-07-T04).
- A rule is listed when its compared quantity (on hand, or available = on hand − reserved) is
  **below** the reorder point. When on hand + on order already reaches the point, the open POs
  cover it: the suggestion is 0 ("covered by on order").
- **On order** = ordered − received on approved and partially received purchase orders, in the
  base unit. Goods receipts post to the **default location** (H-04-T06), so on order counts there
  only. `confirmed: false` — revisit when POs get a delivery location.
- **Rounding** — whole units for a count unit, else the item's quantity precision (≤ 4 decimals,
  the PO line's); then **up to a multiple of the preferred supplier's minimum order quantity**,
  read in the item's base unit (the supplier link has no unit). So the quantity is never below
  the MOQ and is ordered in whole packs. `confirmed: false` — the client may prefer "at least the
  MOQ" without multiples.

## 3. Draft purchase orders

- One draft PO per preferred supplier, dated today, in CAD (POs are in the base currency, E-01);
  one line per suggestion: the item (its description and purchase account), the base unit, the
  suggested quantity and the supplier's **last cost** (when in CAD), else the item's purchase
  price. A row without a supplier needs one chosen on the screen first.
- Nothing is submitted for approval automatically: the review drawer submits.

## 4. Low-stock alerts

- Evaluated once each stock change commits and nightly (07:37 UTC); one open alert per item ×
  location; a nightly **digest** notification (category reminders) names the new alerts once.
- A reorder point of 0 means no alerts.

## 5. Stock take

- **Separate approver** (segregation of duties) is **on by default** (organisation setting
  `stock_take_separate_approver`): the person who submitted the count, or counted any line, can't
  approve it. `confirmed: false`.
- **Blind count** is on by default for a new stock take; counters don't see the snapshot until the
  count is submitted.
- Expected = snapshot at the start + movements of the line since the start (movements created
  after `started_at`), so sales during the count don't show as variances. The approval date of
  the "count" adjustment is the organisation's local date at approval.

# ADR-0011: Inventory costing model — moving average and FIFO, location costing, deterministic recalculation, lock interaction

| | |
|---|---|
| **Status** | proposed — becomes accepted when the H-05 pull request is merged |
| **Date** | 2026-12-01 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | H-05-T01 (the phase plan calls it "ADR-005"; repository numbering is sequential and ADR-0005 is already the partitioning decision, so it is ADR-0011). Implemented by H-05-T03…T12; used by H-06 (batches), H-08 (assemblies), H-12 (COGS-to-profit). |

## Context and problem statement

H-04 made every change of stock an append-only `StockMovement` that posts its journal in the same
transaction (Dr Inventory / Cr GRNI on a receipt, Dr COGS / Cr Inventory on an issue…), with a
**temporary fixed-cost stub** for the cost of anything that has no cost of its own (the item's
standard cost, else its last receipt cost). The stub keeps the GL equal to the valuation, but the
cost of goods sold is wrong as soon as prices move. H-05 (phase plan §6.1, gap 18) must give the
correct COGS and inventory value under the organisation's chosen method, with landed costs,
back-dated receipts and negative stock, **without ever editing a posted movement or a locked
period**. Xero tracks inventory at average cost only, with no FIFO, no locations, no landed cost
and no recalculation (xero_teardown, gap 18) — so there is no behaviour to stay compatible with;
accountants' practice (ASPE 3031 / IAS 2: FIFO or weighted average, consistently applied) is the
reference.

## Decision drivers

1. **GL = valuation, always** — the H-04 tie-out (`tieout_inventory`, rule
   `INVENTORY_GL_MISMATCH`) stays at zero difference after every operation, including
   recalculations and landed costs.
2. **Append-only history** — movements are never updated or deleted (H-04-T02 trigger); a cost
   that turns out wrong is fixed by a new, linked movement with its own journal.
3. **Deterministic** — the same movements give the same costs to the cent, whether costed one by
   one as they arrive or replayed from the start; fixtures with known answers prove it.
4. **Locked periods never move** — a recalculation posts nothing on a locked date.
5. **One place for the arithmetic** — a pure `Decimal` state machine used both by the live
   costing and by the replay, so the two cannot drift.

## Considered options

1. **Cost state machine + cached state + append-only revaluation movements + replay on back-dated
   changes** — chosen.
2. Rewrite the `unit_cost` / `total_cost` of past movements and re-post their journals —
   rejected: breaks the append-only trigger and the posted-journal immutability (ADR-0003), and
   silently changes reports already given to clients.
3. Periodic (period-end) weighted average — rejected: COGS is unknown until the period closes,
   and invoices would post with a placeholder cost; the plan asks for a *moving* average.
4. Standard costing with variances — rejected: not one of the plan's methods; the stub's "base
   cost" is kept only as the last-resort cost of an item that never had a receipt.

## Decision outcome

### 1. Methods and scope

- **Moving weighted average** (default) and **FIFO** are the two methods. The method is an
  organisation setting (`CostingSettings`, H-05-T03).
- **Scope** — the pool a cost is averaged / layered over: the item **organisation-wide**
  (default) or the item **per location** when location costing is on (`per_location`). Under
  organisation-wide costing a transfer between locations moves quantity, never value (both legs
  at the same cost, no journal); under location costing the transfer-out is costed at the source
  and the transfer-in receives exactly that value at the destination.
- **Changing the method or the scope** takes effect only on the **first day of a fiscal year**
  (the organisation's year end, A-05), never before a date that already has stock movements, and
  is audited. Each setting is a dated row (history): the setting in force on a movement's date
  applies. At the change the closing state of the old setting is the opening state of the new one
  (average → FIFO: one opening layer at the average; FIFO → average: Σ layer values ÷ Σ
  quantities; location costing on: each location starts at the organisation average; off: the
  locations are pooled).

### 2. Arithmetic (one state machine, `numo9.inventory.cost_engine`)

All amounts are `Decimal`, half up. Unit costs carry 6 decimals (`COST_PLACES`), values 2.

- **Average state** of a scope: quantity `q`, value `v`, last known cost `c`.
  - Receipt of `r` at total `t`: `q ← q + r`, `v ← v + t`; average `a = v ÷ q` (6 dp) — this is
    the plan's `new_avg = (old_qty × old_avg + rcpt_qty × rcpt_cost) ÷ (old_qty + rcpt_qty)`.
  - Issue of `s`: total `round(s × a, 2)`; an issue of the **whole** quantity takes the whole value
    (no cent left behind).
  - Inventory value **is** `v`; `q × a` equals it within the rounding of `a`.
- **FIFO state**: ordered layers (one per receipt: quantity remaining, value remaining). An issue
  consumes the oldest open layer first, crossing layers as needed (layer exhaustion mid-line);
  the movement's cost is the sum of the values taken, its unit cost the blended cost, and the
  breakdown per layer is kept for the explainer. Inventory value = Σ layer values.
- **Negative stock (back-orders)** — an issue beyond the quantity on hand (allowed only when the
  item allows back-ordering) takes what is on hand at its cost and the rest at the **last known
  cost**; the uncovered quantity is remembered as a *back-order* of that issue. The next receipt
  fills back-orders first (oldest first) and a **correction** of each filled issue posts the
  difference between the receipt cost and the provisional cost (H-05-T10).
- A receipt with no cost of its own (an adjustment without a typed cost) is valued at the current
  average (FIFO: the last receipt cost); a reversal is valued at minus the reversed movement's
  effective cost (its own cost plus its corrections). Under FIFO, reversing a receipt takes its own
  layer first; when part of it was already sold, the goods taken back from other layers cost what
  those layers cost and the difference is a correction against COGS.

### 3. State, history and corrections

- **History is the ledger.** `StockMovement` rows stay append-only. Two columns are added:
  `cost_basis` (where the cost came from: `document` — a goods receipt, bill line, typed cost, the
  credited invoice's cost, and every movement recorded before H-05; `costing` — the costing
  service; `reversal`; `transfer` — the paired transfer-out; `correction`; `landed_cost`) and
  `adjusts` (the movement a revaluation belongs to).
- A **revaluation** is a new movement type with **quantity 0**: value only. Corrections
  (`cost_basis = correction`, `adjusts` = the corrected movement) change a movement's *effective
  cost* = its total cost + Σ its corrections; landed-cost revaluations (`landed_cost`, `adjusts` =
  the receipt) add value to stock on hand. Each posts its journal through `post_journal()`
  (Inventory against the corrected movement's contra — COGS for sales and back-orders, the
  reason's account for adjustments, nothing for transfers). Valuation (Σ total cost) therefore
  stays equal to the GL.
- **Cached state** — `ItemCost` (per item and scope: quantity, value, average, last cost,
  outstanding back-orders) and `CostLayer` (FIFO layers) are a cache of the machine's state after
  the latest movement, locked `FOR UPDATE` while a movement is costed. The cache can always be
  rebuilt by replaying the ledger (and is, after a setting change or when missing).

### 4. Recalculation policy (back-dated movements)

- A movement dated **before** a later movement of the same scope (a back-dated receipt, issue,
  adjustment or landed cost) triggers a **replay** of the item: its movements in `(date, id)`
  order through the state machine from the start of the setting in force, giving each movement
  its *expected* effective cost. Every movement dated on or after the back-dated one whose
  expected cost differs from its effective cost receives a correction for the difference;
  movements before it are never touched. Then the cache is rewritten from the replay.
- The replay is **deterministic** (same input → same corrections), idempotent (a second replay
  finds nothing to correct) and runs in the movement's transaction when the item has at most
  `RECALC_INLINE_LIMIT` (2,000) later movements; beyond that it runs as the org job
  `numo9.inventory.recalculate_costs` with progress (A-08 job tray). Until the job has run, GL
  and valuation are still equal — only the split between inventory and COGS waits.
- Location costing: a transfer-in follows its transfer-out, so replaying the item (all its
  locations in one pass) carries a changed source cost to the destination.

### 5. Lock interaction

- A correction is dated on the corrected movement's date when that date is open, else on the
  **first open date** after the lock / closed period (GL module), with the corrected movement
  named in its narration ("Cost correction of …, dated … — period locked"). Locked periods keep
  their figures; the difference lands in the first open period, as the plan requires.
- A back-dated movement itself goes through the normal lock check (H-04): it can never be dated in
  a locked period, so the movements it affects are always on its date or later.

### 6. Landed cost (H-05-T11)

A bill line's amount (freight, duty, brokerage, insurance) is allocated to one or more goods
receipts' lines **by value** (default), quantity or weight; the penny remainder goes to the
largest line, so the allocation always sums to the amount exactly. For each receipt line the part
still **on hand** (FIFO: the receipt's layer remaining; average: the share of the received
quantity still in the scope) is a landed-cost revaluation Dr Inventory; the part **already sold**
posts Dr COGS; both Cr the bill line's account (the freight expense the bill debited). A receipt
whose goods are all sold gets no revaluation movement, only the COGS line.

### Consequences

- Good: COGS correct under both methods; history never edited; the tie-out stays at zero; every
  cost explainable ("Why this cost?" replays the item up to the movement and shows the average
  arithmetic or the FIFO layers).
- Good: the machine is pure and small, so known-answer fixtures (10 average, 10 FIFO, 5 landed,
  5 back-dated) and a Hypothesis property (value = Σ layers / q × a) test it directly.
- Bad: a back-dated movement on a long history replays the whole item (O(n) for that item); the
  job threshold bounds the request time.
- Bad: corrections add rows to the stock card; they are shown as "Cost correction" lines linked to
  the movement they correct.
- Neutral: movements recorded before H-05 keep their stub cost (`cost_basis = document`); the
  first H-05 costing of an item starts from their totals.

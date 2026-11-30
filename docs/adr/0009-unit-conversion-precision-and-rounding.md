# ADR-0009: Unit conversions are exact ratios; base quantities round half up to the item's precision with the residual kept

| | |
|---|---|
| **Status** | proposed (accepted on merge) |
| **Date** | 2026-11-30 |
| **Deciders** | Numo9 engineering; project lead sign-off with the H-02 pull request |
| **Deliverable / task** | H-02-T16 (units of measure; card risk "rounding drift on fractional conversions") |

## Context and problem statement

H-02 lets a line be entered in one unit (2 box) while stock is held in the item's base unit
(24 ea). Conversions can be fractional (1 ea = 1/12 box), chained (case → box → ea) and used in
both directions. Every conversion that rounds at each step drifts: 1/12 stored as 0.083333 makes
12 × 0.083333 = 0.999996, so a → b → a no longer gives back what was typed, and stock counted
from many small lines slowly disagrees with what was bought. We need one rule for how factors
are stored, how a path's factor is computed, where rounding happens, and what is kept.

## Decision drivers

- No silent drift: round trips give back the original quantity; stock stays explainable.
- Quantities and money stay predictable for people (the money on a line never changes because of
  units).
- One rule for the backend and the editors' preview.
- Cheap to compute on every line save.

## Considered options

1. Decimal factors multiplied step by step, rounding after each step (to 6 dp).
2. Exact ratios (fractions) along the path, rounding only once — the base quantity to the item's
   precision — and keeping the rounding residual on the line.
3. Store every quantity in a smallest unit as an integer.

## Decision outcome

**Chosen option:** 2 — exact ratios, one rounding, residual kept.

- **Stored factors** are `Decimal(18, 6)`, above zero (model and database check): what people
  type ("1 box = 12 ea") is exact; a factor finer than 6 decimals is refused, not rounded.
- **Path factors** are computed as exact `Fraction`s: each stored factor and its inverse are exact
  ratios, so a chain's factor is exact and a → b → a is exactly 1 (property-tested with
  Hypothesis). The `Decimal` factor shown is that ratio to 28 significant digits.
- **Loops**: two paths between the same units must agree; they are considered to agree within a
  relative 1 × 10⁻⁵, because an inverse entered to 6 decimals (1/12 = 0.083333) is off by about
  4 × 10⁻⁶. A loop with a larger disagreement is refused (`inventory.conversion.loop`).
- **One rounding**: base quantity = entered quantity × ratio, rounded **half up** to the item's
  `quantity_precision` (default 4, 0–6). The **residual** (exact − rounded, 12 decimals) is stored
  on the line (`base_qty_residual`), so any rounding is visible and can be summed.
- **Prices**: the line's money is quantity × unit price *in the entered unit* (2 box × 60.00) —
  units never change a document's totals. The price per base unit (`base_unit_price`) is the
  exact price ÷ ratio rounded half up to 6 decimals, for costing.
- **Same rule in the browser**: the grid's base-quantity preview uses the conversions the API
  returns; the server's computation on save is authoritative.

### Consequences

- Good: no drift through chains or round trips; the residual makes every rounding auditable.
- Good: totals, tax and postings are unchanged by units — the calculator still sees quantity ×
  price.
- Bad: a count-based item can get a fractional base quantity (2.5 ea) — flagged on the line, not
  blocked, so the person decides.
- Bad: residuals of many lines may add up; H-04 (stock movements) decides whether to post or
  adjust them, using the stored residuals.

### Confirmation

`backend/tests/test_items_unit_converter.py` (round-trip property, chains, loops),
`test_documents_line_unit_hook.py` (2 box @ 60.00 → 24 ea @ 5.00, residual), the shared parser
fixtures in `backend/tests/fixtures/items/`.

## Pros and cons of the options

### Option 1 — round each step

- Good, because simple Decimal arithmetic.
- Bad, because chains and inverses drift (0.999996), round trips fail, loops can't be checked
  reliably.

### Option 2 — exact ratios, one rounding, residual kept

- Good, because exact, auditable, and the factor precision people type is kept as typed.
- Bad, because the converter works with fractions internally (negligible cost for short paths).

### Option 3 — integer smallest units

- Good, because integers never round.
- Bad, because there is no common smallest unit across item conversions (1 bag = 25 kg, 1 box =
  12 ea), and people don't think in grams of chairs.

## More information

Phase 2 plan, H-02 card (business rules, risks); `numo9.items.units`, `numo9.documents.lines`;
user guide [Units of measure](../user-guide/units-of-measure.md). Revisit with H-04 (stock
movements and costing).

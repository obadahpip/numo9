# Units of measure

Buy by the case, stock by the each and sell by the box: every item can be counted in more than
one unit, and Numo9 converts between them exactly.

## The unit catalogue

**Inventory → Units of measure** lists your units, grouped by what they measure — count, mass,
volume, length and time. Every organisation starts with 14 units:

| Count | Mass | Volume | Length | Time |
|---|---|---|---|---|
| ea (each), box, case, dz (dozen), pk (pack), pr (pair) | kg, g | L, mL | m, cm | h, min |

- **Add unit** for your own (a pallet, a roll): a short **code** without spaces (`plt`), a
  name and, if you want, a French name.
- **Codes are never translated**; names are. A French-speaking colleague sees *Boîte* where you
  see *Box*, and both see `box`.
- A default unit can be renamed but keeps its code.
- The **in use** badge says how many items use a unit (and, in its tooltip, how many document
  lines). A unit in use can't be deleted — Numo9 says how many items and lines use it; choose
  another unit on those items first. Documents always keep the unit they were entered in.

## An item's units

Open an item and expand **Units**:

- **Base unit** — the unit stock is held in. Every new item starts in *each* (`ea`); tracked
  stock must have one. Once the item has stock movements, or document lines whose quantity was
  converted to it, the base unit is **locked** and the editor says why: changing it would restate
  past quantities. Add a conversion instead.
- **Purchase unit** and **sales unit** — the units new purchase and sales lines start in (else
  the base unit).
- **Quantity precision** — how many decimals the base quantity keeps (4 by default, 0 to 6).

### Conversions

A conversion says **1 from-unit = factor to-units**: *1 box = 12 ea*. The factor is exact to six
decimals and always above zero.

- **This item** conversions apply to one item (*1 box = 12 ea* of this chair; *1 bag = 25 kg*
  of this flour — an item conversion may link a count to a mass).
- **All items** (global) conversions apply everywhere, inside one dimension: *1 kg = 1,000 g*,
  *1 L = 1,000 mL*, *1 m = 100 cm*, *1 h = 60 min* and *1 dz = 12 ea* come with every
  organisation.
- Numo9 tries the item's conversions first, then the global ones. When the item defines a pair
  itself (a baker's dozen of 13), its factor wins.
- **Chains** are followed: with *1 case = 2 box* and *1 box = 12 ea*, a case is 24 each.
- A **loop with a different factor** is refused (*1 case = 2 box*, *1 box = 12 ea* and
  *1 case = 30 ea* can't all be true). The same loop with the factor that agrees is accepted.

### The tester

Type a quantity with a unit — `2 case`, `3bx`, `24` — and the tester answers as you type:
**2 case = 48 ea**, *via case → box → ea*. If there is no path it says which units it can't
link and where to add the conversion.

## Units on document lines

Purchase orders, bills and invoices show a **Unit** column next to **Qty**, and a **Base qty**
column.

- Pick the unit from the list. Each unit shows its conversion for the line's item
  (*box — 1 box = 12 ea*); units with no conversion are listed but greyed out.
- Or type it with the quantity: **`2 box`**, **`2bx`**, **`2 boxes`** — when you leave the cell,
  the number stays in Qty and the unit moves to the Unit column. A plain **`24`** keeps the line's
  unit. A unit Numo9 doesn't know stays in the cell, flagged, with a message.
- The **unit price is per entered unit**: 2 box at 60.00 is 120.00. Numo9 also keeps the price
  per base unit (5.00 per each), the cost or price your stock reports use.
- The base quantity is the entered quantity times the factor, rounded to the item's precision
  (2 box → 24 ea). A fractional base quantity of a counted item (*2.5 ea*) is flagged, never
  blocked.
- Copies keep the unit: copying an invoice, recurring invoices and bills, a bill from a purchase
  order, and invoice revisions.

Goods receipts and stock adjustments will take units too when stock movements arrive.

## Rounding

Factors keep six decimals; base quantities keep the item's precision (four by default) and are
rounded half up. When rounding changes a base quantity, the difference (the *rounding residual*)
is kept on the line, so nothing is lost silently — see
[ADR-0009](../adr/0009-unit-conversion-precision-and-rounding.md) for the details.

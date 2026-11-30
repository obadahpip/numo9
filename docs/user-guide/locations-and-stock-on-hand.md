# Locations and stock on hand

With the Inventory product, Numo9 knows how many of each tracked item are where. Stock is kept by
**location** — a warehouse, a store, a van — and each location can hold **zones** and **bins**.
On hand is never typed in: it is the sum of the item's stock movements at the location.

!!! note "What is available today"
    This release adds locations, the stock level kept per item and location, the stock checks
    and back-ordering settings. The screens and API arrive with the next H-03 tasks and the stock
    movements with H-04 — the sections marked *Coming next* describe them as designed
    (wireframes in the [design notes](../design/wireframes.md)).

## Your first location: Main

The first time your organisation has the Inventory product (a package that includes it, a trial
or an add-on), Numo9 creates one location, **Main** (code `MAIN`), and makes it the **default**.
Organisations that already had Inventory got it with this release. Rename it — *Main
Warehouse*, *Montréal Store* — and add more locations as you need them.

## Locations, zones and bins

Locations form a tree of at most **three levels**: warehouse → zone → bin (for example *Main
Warehouse › Zone A › Bin A-01*).

- **Code** — short, without spaces (`MAIN-A-01`: letters, digits, dot, dash, underscore; 32
  characters at most). Codes are unique in the organisation and case doesn't matter.
- **Name** — what people see. **Address** — optional, usually on the top-level location.
- **Moving a location** under another one moves everything inside it. Numo9 refuses a move that
  would go deeper than three levels or put a location inside itself.

## One default location

Exactly one location is the **default** (★): new documents start there. **Make default** on
another location moves the star in one step. An archived location can never be the default.

## Stock on hand, reserved, available, on order

For each item and location Numo9 keeps:

| Figure | Meaning |
|---|---|
| **On hand** | The sum of the item's stock movements at the location. |
| **Reserved** | Promised to confirmed sales orders (when reservations are turned on). |
| **Available** | On hand − reserved. |
| **On order** | On approved purchase orders, not received yet. |

Quantities are in the item's **base unit** (see units of measure) with up to six decimals.
Services and untracked goods never have stock.

## When stock would go below zero

Issuing more than is on hand at a location is refused, with a message that says how much is
there and what to do:

> Only 6 units of SKU CH-100 are in Main Warehouse. Reduce the quantity to 6, choose another
> location, or turn on back-ordering for this item.

Receipts are never refused. Two people issuing the last unit at the same moment can't both
succeed: Numo9 checks the quantity while it holds the item's stock row.

**Back-dated issues** are checked on their own date *and every later date*, so an issue dated
3 November can't leave an issue of 10 November short. The message names the date, the quantity
and the location. (Until stock movements arrive there is no history, so today's level is used.)

### Back-ordering

Turn on **back-ordering** to let an item be issued beyond what is on hand — its stock goes below
zero until the goods are received.

- **Organisation default**: *Allow back-orders by default*, off unless you change it. It is
  part of the organisation settings (`inventory_allow_backorder` in the settings API today;
  *coming next:* a switch on the Inventory settings screen).
- **Per item**: an item can allow or refuse back-orders whatever the default is; an item without
  its own setting follows the organisation. *Coming next:* the setting in the item editor
  (Stock section).

An item already below zero can't be issued further once back-ordering is turned off; receive
stock first.

## Archiving a location

Archive a location you no longer use. It disappears from pickers; past movements keep naming it.

- A location that still **holds stock** — on hand above or below zero, in it or in a zone or bin
  inside it — can't be archived. Transfer the stock elsewhere or adjust it to zero first:

    > Montréal Store (MTL) holds 1,212 units of 2 items, so it can't be archived yet. Transfer
    > the stock to another location or adjust it to zero, then archive it.

- Archiving a location archives the zones and bins inside it too.
- Archiving the **default** (or a location with the default inside) asks for the **new
  default** first. Your only active location can't be archived.
- An archived location takes no new stock. **Restore** brings it back.

## History

Adding, renaming, moving, making default, archiving and restoring a location are in the audit log
with the old and new values (**Settings → Audit log**, record type *Location*). Stock changes are
recorded by their stock movements.

## Coming next

- **Locations screen** (H-03-T09): the tree with drag to move, the default star, archive and
  restore.
- **Stock on hand** (H-03-T10): items × locations with low-stock and out-of-stock chips, an
  *as at* date and export.
- **Stock card** (H-03-T11): every movement of an item with the running quantity and a link to
  its document; the item's **Stock** tab and list badge (H-03-T12).
- **API** (H-03-T08): `/api/v1/o/<org>/inventory/locations`, `stock-levels` and an item's
  `stock-card`.
- **Stock movements** (H-04): receipts, issues, adjustments and transfers that change on hand.

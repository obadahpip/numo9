# Assemblies and bills of materials

*For bookkeepers and warehouse staff (H-08). Closes Xero gap #18 (no bills of materials or
assemblies).*

Some of what you sell is put together from other items you stock: an **Oak dining set** (SET-5)
is one Oak table, four Oak dining chairs, a hardware kit and a little wood stain. Numo9 keeps a
**bill of materials** (BOM) for such an item and **builds** it: the components leave stock at
their cost and the finished item enters stock at the sum of those costs, plus any labour or
overhead you add — in one transaction, with the journals that keep the general ledger's inventory
equal to the stock valuation.

Assemblies are **single level**: a bill lists stock items, not other bills to expand. You can
still build a sub-assembly first (it is a stock item with its own bill) and use it as a
component.

## The Bill of materials tab — Items › *item* › Bill of materials

Every tracked stock item has a **Bill of materials** tab next to Details, Stock and
Batches/Serials. Reading it needs the `inventory.stock.view` permission; editing bills and
drafting builds needs `inventory.stock.manage`; posting a build or an unbuild needs
`inventory.stock.post` (they post journals).

### Versions

A bill has **versions** — v1, v2… — each with an **effective date** and a status:

| Status | Meaning |
|---|---|
| **Draft** | Being prepared. Only a draft can be edited or deleted. |
| **Active** | In force from its effective date until the next active version's date. |
| **Archived** | Out of force; kept with the builds that used it. |

The version used on a date is the active one with the latest effective date on or before it. Two
active versions can't share an effective date.

**An active version is never edited.** To change the components, choose **New version**: Numo9
copies the version into a new draft dated today (you can change the date), you edit the draft and
**Activate** it. The builds made with the earlier version keep their bill — the tab shows how
many builds used each version.

### Components

The grid of a draft lists, for each component:

| Column | |
|---|---|
| **Component** | A tracked stock item, once per version. Services and untracked goods have no stock to issue — add labour as the labour / overhead line instead. |
| **Qty per unit** | How much of it one assembled unit uses, in the component's **base unit** (0.25 L of stain, 4 chairs). Up to six decimals. |
| **Scrap %** | Optional waste, from 0 to 99.99 %. |
| **Gross qty** | Qty per unit × (1 + scrap %): what one unit really consumes. |
| **Unit cost / Line cost** | Current costs from the roll-up below. |

**Add component** adds a line; **Save draft** saves it. Numo9 refuses:

- the assembled item as its own component;
- a **cycle across bills** — for example a table whose bill uses the dining set, when the dining
  set's bill uses the table. The message names the path (`SET-5 → TB-200 → SET-5`). Drafts count
  too, because they can be activated; archived versions don't.

**Labour / overhead per unit** (optional) is the amount added to each assembled unit's cost —
assembly time, a share of the workshop's overhead — credited to the **absorption account** you
choose (for example *5160 Labour absorbed*). It is the default of the build dialog.

### Cost roll-up preview

Choose a location and a quantity: the roll-up shows each component's needed quantity at **current
costs** (the costing method's — moving average or FIFO — at that location), the components total,
the labour / overhead and the **cost per unit**:

> Roll-up = Σ current cost × qty per unit × (1 + scrap %) × quantity, plus labour / overhead.

It is a preview: a build posts at the costs **on its own date**.

### Can build up to N

Under the roll-up, the **max-buildable indicator** says how many whole units the stock on hand at
the location allows, and which component limits it:

| Colour | Meaning |
|---|---|
| Green | Enough for the quantity you typed. |
| Amber | Fewer: "Can build up to 6 at Main Warehouse — limited by CH-100 Oak dining chair (26 on hand)". |
| Red | None can be built now: the component that stops it is named. |
| Grey | No active bill yet. |

Per component, on hand ÷ gross quantity per unit, rounded down to whole units; the lowest wins.
Components that may be **back-ordered** (Items › Details › *Allow back-orders*) are flagged but
don't limit — they can go below zero.

## Building — Build…

**Build…** opens the build dialog for the version in force:

1. **Quantity, location, date** (and a reference). The bill used is the one in force on the date.
2. **Components** — for each: **needed** (quantity × gross quantity per unit, **rounded up** to
   the component's precision; whole units for serial-numbered components), on hand, unit cost,
   cost and a status: **OK**, **Short** (blocks the build) or **Back-order** (allowed for that
   component, doesn't block). The limiting component is highlighted.
3. **Batches / serials** — components tracked by batch or serial number have the same picker as
   stock adjustments (**Ctrl+B**, paste many, range, scan; **Suggest (first expiry first)** for
   batches). Batches you leave unpicked are taken first-expiry-first-out when the build posts;
   serial numbers must be picked. An assembled item tracked by batch or serial number names the
   batch or serial numbers of the units made.
4. **Labour / overhead** — defaults to the bill's amount per unit × quantity; change it or set it
   to 0. An amount needs its absorption account.
5. **Preview** — components at cost + labour / overhead = finished goods (quantity × unit cost).

**Build N** posts, numbered `BLD-0001`, `BLD-0002`… If a component is short at the location (and
can't be back-ordered), nothing moves and Numo9 lists each short component with what is on hand
and what is needed — reduce the quantity or receive more, then build again. A date in a locked
period is refused.

### What a build posts

- An **assembly issue** of each component at its cost (its batches / serial numbers included).
- An **assembly receipt** of the finished item at Σ component costs + labour / overhead; its unit
  cost is that total ÷ quantity (six decimals).
- **Journals**, so GL inventory = valuation:
    - components and finished item on **different inventory accounts**: Dr finished-goods inventory
      / Cr component inventory; on the **same account**, they net to zero and nothing posts;
    - labour / overhead: Dr inventory / Cr the absorption account.

A build of 10 Oak dining sets consumes 10 tables, 40 chairs, 10.5 hardware kits (5 % scrap) and
2.55 L of stain (2 % scrap) and adds 10 sets at 475.311 each (4,503.11 of components + 250.00
labour).

## Builds and unbuilding

The tab lists the item's builds — number, date, quantity, location, bill version, total cost and
status, with a link to the build's stock movements.

**Unbuild…** on a posted build reverses it: every movement at **the same costs** (components back
at the location with their batches / serial numbers, finished goods out) and its journals. Give a
**reason**; the date defaults to the build's (lock dates apply). The finished goods must still be
on hand — if some were sold, Numo9 refuses and says how many are left. The build is marked
**Unbuilt** with the date and reason. An unbuild reverses the whole build: to take apart only some
units, unbuild it and build the smaller quantity again.

## Good to know

- **Bills change, history doesn't**: builds keep the version they used and the costs of their
  date. A later back-dated receipt of a component doesn't re-cost finished goods already built.
- Only **tracked stock items** can be built or used as components.
- Multi-level bills (expanding a component's own bill automatically) are out of scope: build the
  sub-assembly first.
- API: `inventory/boms` (versions, `roll-up`, `max-buildable`, `activate`, `archive`,
  `new-version`) and `inventory/builds` (`post`, `unbuild`) — see the API reference.

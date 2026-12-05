# Margins and price scenarios

*For owners and managers (H-12, Inventory pricing). Beyond Xero, which has no contribution-margin
view and no price modelling: Numo9 takes profit from revenue down to the **contribution margin**
of each item, category, location or customer, and lets you model price changes — with guard rails
— before anything changes on a price list (EXTRA X5).*

!!! warning "Projections are estimates"
    Every figure of a price scenario is an **estimate**: it is worked from the sales of the
    baseline period you choose, the elasticity you type and today's costs and variable cost rules.
    It is not a forecast. **No price changes until you apply a scenario** to a price list, and
    applying shows you a preview first. The screens label projections "Estimate" and repeat
    this sentence.

## Margins — Inventory › Margins & pricing

Its address is `/o/<organisation>/inventory/analytics/margins` (also `/o/<organisation>/margins`).
It needs the Inventory product (feature *inventory pricing*) and the permission *See margins and
contribution margin, variable cost rules and price scenarios*, which every role that can see
inventory has.

Choose a **period** (the same presets as Best sellers, or custom dates) and **group by** SKU,
category, location or customer. Each row shows:

| Figure | Definition |
|---|---|
| **Units** | Net units sold (credit notes deducted), in the item's base unit. |
| **Revenue** | Net revenue before tax, in Canadian dollars (the sales analytics, H-09). |
| **COGS** | Cost of goods sold from the costing (cost corrections included). Services and untracked goods carry no cost: **n/a**. |
| **Gross profit** | Revenue − COGS. |
| **GM %** | Gross profit ÷ revenue × 100 (formula `inventory.gross_margin_pct`). Not defined without revenue. |
| **Variable costs** | The costs beyond COGS that move with sales, from your variable cost rules (below). |
| **Contribution margin (CM)** | Revenue − variable costs, where variable costs = COGS + the other variable costs (formula `inventory.contribution_margin`). |
| **CM %** | CM ÷ revenue × 100 (formula `inventory.cm_ratio`). Not defined without revenue. |
| **CM / unit** | CM ÷ units. Not defined without units. |

**Fixed costs are excluded** — rent, salaries and other costs that don't move with sales are shown
separately with the management KPIs (H-13). A category row opens its SKUs (▸); a SKU opens the
item. The totals bar stays at the bottom while you scroll.

The **waterfall** walks the totals from revenue to contribution margin: revenue → COGS → gross
profit → each kind of variable cost → CM. Costs are written with a minus sign ("− Commissions"),
so the colour only repeats it; **Table** shows the same figures with their share of revenue.

### Variable cost rules

A rule says what a sale costs beyond its goods: **freight-out**, **commissions**, **payment
processing**, **packaging** or **other**. Each rule has:

- a **scope** — one item, one category (its sub-categories included) or the whole organisation;
- a **type** — an **amount per unit** sold, a **% of revenue** or a **% of cost** (the COGS of the
  units sold);
- optional **expense account** it is booked to (for reference — the margin view posts nothing);
- **effective dates** — a sale counts the rules in force on its date.

For each kind of cost the **most specific** rule wins: the item's, else the nearest category's (a
sub-category before its parent), else the organisation's. Different kinds add up. Two rules of
the same kind for the same scope can't overlap in time: end the old rule before the new one
starts. Rules are managed through `/inventory/pricing/variable-costs` (permission *Create, edit,
project and discard price scenarios, and manage variable cost rules*) and every change is in the
audit log.

### The formulas (Formula Registry)

CM, CM % and GM % come from the Formula Registry (H-11): `inventory.contribution_margin`
(R − C − V), `inventory.cm_ratio` (CM ÷ R) and `inventory.gross_margin_pct` ((R − C) ÷ R × 100).
They are **Numo9 defaults — replace with client formula**: when your accountant's formula is
loaded and approved as a new version, the margins use it from its effective date. The screen names
the version used under the table.

## Price scenarios — Inventory › Price scenarios

Start a scenario from **Margins & pricing** ("New scenario" for the SKUs shown or the category
opened, with the period as baseline), or from **Movement & cover** ("Create markdown scenario" for
slow or dead stock: a draft at −20 % ending in .99, which you then adjust). The list is at
`/o/<organisation>/inventory/pricing/scenarios`.

In the editor, for the selected lines (or every line) or line by line:

| Setting | What it does |
|---|---|
| **Change** | **+ / − %** of the current price, **+ / − $**, a **target margin %** (gross margin on the item's landed unit cost: price = cost ÷ (1 − margin)), or a **target price**. |
| **Elasticity** | The % change in units for a 1 % change in price. **0** (the default) keeps units at the baseline; −1.5 means a 10 % price cut sells about 15 % more. |
| **Rounding** | To the cent, ending in **.99** or **.95** (the nearest such price), to the **nickel**, or to the **whole dollar**. |
| **Expected units** | For an item that didn't sell in the baseline period: the units you expect. |

Current prices come from the scenario's price list (the quantity-1 price in force), else the
item's base sales price.

### How a line is projected

- **New price** = the change on the current price, never below 0, then rounded.
- **Units** = baseline units × (1 + elasticity × price change %). Units never go below 0: a line
  that would is shown at 0 and flagged.
- **Revenue** = baseline revenue × (new price ÷ current price) × (units ÷ baseline units) — so a
  scenario that changes nothing projects exactly the baseline, discounts included. Without
  baseline sales: new price × expected units.
- **COGS** = the baseline's average unit cost × units (the landed unit cost without baseline
  sales).
- **Variable costs** = your rules in force on the projection day, on the projected units, revenue
  and COGS.
- **CM** = revenue − COGS − variable costs (the registry formula). The **profit impact** is the
  change in CM: fixed costs don't move with price.

The editor shows each line side by side — baseline → projected units, revenue, variable costs and
CM — with the change written with its sign ("+$6.00", "−$12.01"), and a totals bar.

### Guard rails

Warnings never block a scenario; they say what to look at:

- **Below landed cost** — the new price is under the item's unit cost (landed costs included).
- **Below the minimum margin** — the projected CM % is under your minimum (`/inventory/pricing/settings`,
  0 % by default = below break-even).
- **Units shown as 0** — the elasticity took units below 0.
- **No sales in the baseline** — enter expected units to project the item.
- **Archived item**, **no current price** (set a target price) and **no landed cost** (a target
  margin can't be worked out).

### Compare

Tick up to **three** scenarios in the list and choose **Compare**: units, revenue, COGS, variable
costs, CM, Δ CM against the baseline, CM % and the warnings, side by side. The scenario with the
highest Δ CM is named. When the baselines differ, each Δ is against the scenario's own baseline.

## Apply a scenario to a price list

**Apply…** asks for an explicit **price list** and **effective date** (today or later), then
**Preview** shows each line's price now → new price, from when, and when the old price ends.
Nothing has changed at this point. **Apply** then:

- adds a **new price from the effective date** for each line; the price in force **ends the day
  before** — history is kept, nothing is overwritten;
- leaves alone a price that already **starts on that date** (the line is skipped with the reason),
  skips unchanged prices, and keeps prices planned for later (the new price ends the day before
  them); quantity-break prices are not touched;
- needs the permission **Apply price scenarios to price lists** and a list in the scenario's
  currency;
- records every price change in the **audit log** under one operation ("Price scenario …
  applied to … from …"; the result links to it), and marks the scenario **Applied**.

A scenario of more than 200 items applies in the background: the step follows its progress, then
shows one result per item (changed, added, skipped or failed with the reason). A failed line keeps
its old price; running the apply again finishes the rest.

## Where the figures are checked

Every definition above is reproduced by fixtures worked by hand in
`backend/tests/fixtures/inventory/pricing/`: `margins.yaml` (contribution margin = revenue −
variable costs on every row) and `scenarios.yaml` (the projection formulas), read by
`tests/test_inventory_pricing_fixtures.py`.
Accountant sign-off of the definitions is pending with the H-12 pull request, like the H-09 and
H-10 analytics.

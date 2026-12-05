# KPI glossary — management-accounting KPIs

H-13-T14 · Deliverable H-13 (Management-accounting KPIs & dashboard). What each KPI on the
**Management KPIs** screen (`/reports/kpis`), the dashboard widget "Management KPIs" and the
management-pack section means, how it is computed, where each figure comes from, and how a
deliverable adds KPIs (FN-05 adds the finance group).

!!! warning "Numo9 default formulas — client formulas not yet received"
    Every formula below is a **Numo9 default** ("Numo9 default — replace with client formula" in the
    Formula Registry, ADR-0014). The client's management-accounting material (Agreement 9.1(b)) is
    not yet received: see [Client KPIs](client-kpis.md). When a client formula is approved for a
    KPI it replaces the default (organisation → practice → platform resolution) and the tile loses
    its "Default formula" badge; this page then describes the default only.

## Reading a tile

- **Value** — the KPI for the period, rounded half-up to the KPI's decimals, in its unit:
  `%`, `×` (a ratio), days, units or CAD.
- **Change** — against the compare period (previous period of the same length — whole months
  shift by months — or the same period last year): value − compare value, in the KPI's unit;
  **percentage points** for % KPIs. ▲ / ▼ show the sign; whether it is good depends on the
  direction.
- **Status** — with an organisation threshold: **On target**, **Watch** or **Alert** (words first,
  colour only repeats them). For a higher-is-better KPI: on target at or above the target, alert
  at or below the alert level, watch between; mirrored for lower-is-better KPIs. No threshold, no
  chip. Thresholds are set in the details drawer (permission `reports.kpis.manage`, audited).
- **Sparkline** — the last 6 periods of the same length; the numbers are in the details' trend
  table (12 periods).
- **n/a** — never 0 or ∞ in place of a value that can't be computed. The tile says why:

| Reason | When | What to do |
|---|---|---|
| `kpis.fixed_costs_unmapped` | The KPI needs fixed costs and no account is mapped | Map cost accounts (link on the tile) |
| `kpis.no_data` | Every input is 0 (a period with no data) | Choose another period |
| `kpis.division_by_zero` | An input it divides by is 0 — the sentence names it | — |
| `kpis.not_defined` | The formula gives no number (e.g. an input outside the formula's declared range) | Check the formula in the registry |
| `kpis.unbound_input` | A (client) formula uses an input with no data source | Add the source to the catalogue (a task) |
| `kpis.no_formula` | No approved formula applies on the period's last day | Approve a formula version |

## The KPIs (group Inventory)

Symbols are the formula inputs; each is bound to a **data source** (next section).

### Profitability

| KPI | Formula (Numo9 default) | Unit · decimals | Direction | Meaning |
|---|---|---|---|---|
| Gross margin (`kpi.inventory.gross_margin_pct`) | `(R - C) / R * 100` | % · 1 | higher is better | Revenue less cost of sales, as a share of revenue |
| Contribution margin (`…contribution_margin_pct`) | `(R - V) / R * 100` | % · 1 | higher | Revenue less variable costs, as a share of revenue |
| GMROI (`…gmroi`) | `(R - C) / AI` | × · 2 | higher | Gross margin return on inventory: gross margin per dollar of average inventory at cost |

### Efficiency

| KPI | Formula | Unit · decimals | Direction | Meaning |
|---|---|---|---|---|
| Inventory turnover (`…inventory_turnover`) | `C / AI` | × · 2 | higher | How many times the average inventory was sold in the period (**not annualised**, as H-10) |
| Days inventory outstanding (`…dio`) | `AI / C * N` | days · 1 | lower | How many days of cost of sales the average inventory represents |
| Sell-through (`…sell_through_pct`) | `U / (O + RU) * 100` | % · 1 | higher | Units sold out of the units available (on hand at the start + received) |

### Risk

| KPI | Formula | Unit · decimals | Direction | Meaning |
|---|---|---|---|---|
| Stock-out rate (`…stockout_rate_pct`) | `S / T * 100` | % · 1 | lower | Share of item × location days with nothing on hand |
| Break-even units (`…break_even_units`) | `F / ((R - V) / U)` | units · 0 | lower | Fixed costs ÷ contribution margin per unit sold |
| Margin of safety (`…margin_of_safety_pct`) | `(R - F * R / (R - V)) / R * 100` | % · 1 | higher | Revenue above break-even revenue (fixed costs ÷ contribution-margin ratio), as a share of revenue |

Worked example (the default-KPI fixture, `backend/tests/fixtures/analytics/default_kpis.yaml`):
R 248,310, C 152,960, V 171,000, AI 83,000, N 92, U 4,200, O 3,100, RU 5,600, S 620, T 10,000,
F 52,000 → gross margin 38.4 %, contribution margin 31.1 %, GMROI 1.15, turnover 1.84, DIO
49.9 days, sell-through 48.3 %, stock-out rate 6.2 %, break-even 2,825 units, margin of safety
32.7 %.

## Data sources

The fixed catalogue (`numo9.kpis.sources`) — the only figures a formula can read; there is no free
SQL. Every source is computed for the period (`from` … `to`, both included) of the organisation, in
the accounting book.

| Code | Symbol in the defaults | Unit | Definition |
|---|---|---|---|
| `revenue` | R | CAD | Revenue section of the profit and loss (posted entries; the figures of the P&L report) |
| `cogs` | C | CAD | Cost of sales section of the profit and loss |
| `item_revenue` | — | CAD | Σ net revenue of the H-09 sales facts (lines with an item) |
| `item_cogs` | — | CAD | Σ COGS of the sales facts, cost corrections included |
| `units_sold` | U | units | Σ base quantity of the sales facts of **tracked** items, net of returns and voids |
| `avg_inventory_value` | AI | CAD | Σ daily closing stock values (H-10 snapshots) ÷ days of the period; a day without stock is 0 |
| `on_hand_value` | — | CAD | Closing stock value of the period's last day |
| `opening_units` | O | units | Tracked stock on hand at the close of the day before the period |
| `units_received` | RU | units | Receipts and assembly receipts of the period, net of their reversals (transfers are internal) |
| `stockout_days` | S | item-days | Over the item × location pairs with stock rows in the period or the day before: counted days (from the period start, or the pair's first row when it had nothing the day before) with nothing on hand |
| `stock_days` | T | item-days | The counted item × location days of the same pairs |
| `days` | N | days | Calendar days of the period |
| `fixed_costs` | F | CAD | Net movement (debits − credits) of the accounts mapped as **fixed costs**; n/a until something is mapped |
| `variable_costs` | V | CAD | `cogs` + net movement of the accounts mapped as **variable costs** that are not already in cost of sales |

**Cost accounts** (Reports › Management KPIs › Cost accounts, `/reports/kpis/cost-accounts`):
choose expense accounts (a parent account includes its sub-accounts) or account groups (every
account of a sub-type: cost of sales, operating expense, amortization, other expense) as fixed or
variable costs — an account is one or the other, never both. Changes are audited.

## Figures, freshness and caching

- The figures are the same everywhere (screen, export, widget, management pack): one evaluation
  service (`numo9.kpis.evaluation`) per period, with the formula resolved for the organisation on
  the period's last day.
- A period's KPIs are cached; the cache key carries a **data version** read from the database at
  every request (postings and reversals, the chart, settings, the last stock movement and sales
  fact, the snapshot state, the cost mapping, the KPI definitions and the `kpi.*` formulas), so a
  posting or a newly approved formula shows at once. Thresholds are applied after the cache.
- "Figures as of" is when the period was computed.

## Exports

- **PDF** (Letter) and **XLSX** of the tiles shown: section, KPI, value, compare, change, status,
  threshold, n/a reason, formula key, version, default / client formula, expression; the XLSX also
  lists every input per KPI.
- **Detail XLSX** from the drawer: the inputs in the period and the compare period, the trend, the
  formula and its source note.

## APIs

Under `/api/v1/o/<org>/analytics/kpis` (OpenAPI: `kpis_*` operations). Permissions
`reports.kpis.view` (read, export) and `reports.kpis.manage` (thresholds, cost accounts). Each
group's figures are gated by the group's feature key — 402 without the product (Inventory for the
inventory group); the cost-account mapping is an organisation setting shared by every group.

| Endpoint | Purpose |
|---|---|
| `GET ?group=&preset=&compare=&trend=` (or `from=&to=` instead of `preset`) | The grid (defaults: inventory, this quarter, previous period, 6) |
| `GET export?…&type=xlsx` (or `pdf`) | The grid exported |
| `GET {key}/detail?…` / `GET {key}/export?…` | One KPI with a 12-period trend and compare inputs; as XLSX |
| `PUT {key}/threshold` `{target, alert}` / `DELETE` | The organisation's threshold |
| `GET` / `PUT cost-accounts` | The cost-account mapping |

## Adding KPIs — the registration API (FN-05 and later)

A deliverable adds a **group** of KPIs without touching H-13 (`numo9.kpis.registry`):

1. **Group** — `declare_group(KpiGroup(code, label, feature, sections, permission=None))`: the
   feature key gates the group (402 by the APIs, the gate in the widget and the pack section); the
   sections order its tiles; an optional extra permission is checked on top of `reports.kpis.view`.
2. **Data sources** — `register_source(KpiDataSource(code, label, description, unit, resolver,
   href))`; the resolver receives a `SourceContext` (organisation, start, end, book; `ctx.value`,
   `ctx.memo`, `ctx.shared_memo`) and returns a `SourceValue(value | None, reason, message,
   action)`. A source is a reviewed function with tests — never free SQL.
3. **Formulas** — a `numo9.formulas.seeding.DefaultFormula` per KPI under the KPI's key
   (`kpi.<group>.<name>`), declared with `numo9.formulas.seeding.declare(...)`.
4. **KPIs** — `KpiSpec(key, group, section, name, description, formula_key, bindings, unit,
   decimals, direction, position)` declared with `declare_kpis(...)` (checked: group, section, key
   prefix, catalogue sources, unit, direction); names marked with `gettext_noop` for translation.
5. **Migration** — a data migration with `numo9.formulas.seeding.seed_operation(*formulas)` and
   `numo9.kpis.registry.seed_operation(*specs)`; both are also re-seeded after every migrate.
6. **Widget and pack** — the K-05 widget "Management KPIs" takes a `group` setting; call
   `numo9.kpis.pack.register_group_section("<group>")` to contribute a management-pack section.

The K-06 management pack (built separately) picks up `numo9.kpis.pack.SECTIONS`:
`SECTIONS["kpis.inventory"].build(organisation, start, end, compare="previous")` returns a plain,
translated section — title, gate (when the product is missing), columns and one row per KPI with
value and compare value with units, change, status words and formula kind.

## Client formulas

Loaded with `manage.py load_client_kpis` as approved versions (author + a different approver);
the acceptance fixtures in `backend/tests/fixtures/analytics/client_kpis.yaml` are xfail (strict)
until the material is received — see [Client KPIs](client-kpis.md#loading-procedure-h-13-t11).

# Client management-accounting KPIs

H-13-T01 · Deliverable H-13 (Management-accounting KPIs & dashboard). This page records the
client's KPI list and formulas, extracted from the management-accounting material the client
supplies under Agreement 9.1(b), with the **source page of every formula**. It is the input of
H-13-T11 (load the client's formulas as approved versions) and of the client cases in
`backend/tests/fixtures/analytics/client_kpis.yaml` (H-13-T12). FN-05-T02 adds the finance KPIs in
the [Finance KPIs](#finance-kpis-fn-05) section below.

!!! warning "Client material: not yet received"
    **Status on 2026-12-05: not yet received.** No management-accounting material (KPI list,
    formulas, worked examples) has been delivered by the client. Until it arrives:

    - the dashboard runs on the **Numo9 default** formulas listed below (every tile carries the
      "Default formula" badge, and the formulas are labelled "Numo9 default — replace with client
      formula" in the Formula Registry);
    - the client columns of the tables below are empty (—);
    - the client fixture cases stay **xfail (strict)** — they are reported, never passed.

    When the material arrives, follow the [loading procedure](#loading-procedure-h-13-t11) —
    this page is filled first, then the formulas are loaded and the fixtures flipped.

## What is needed from the client

1. The list of KPIs the client uses for inventory and pricing management, with the name used in
   the client's reports (English and French if both exist).
2. For each KPI, the **formula as written in the material** (copied verbatim, with the page or
   sheet and cell reference), the meaning of every term, and the period convention (per month,
   per year, annualised, average of opening and closing or of daily balances).
3. One **worked example per KPI** with the input figures and the expected result, to be used as
   the acceptance fixture ("each KPI matches the client's source formula on a fixture").
4. Targets or alert levels the client applies, if any (they become organisation thresholds,
   not formulas).
5. Which general-ledger accounts the client treats as **fixed costs** and which as **variable
   costs** besides cost of goods sold (the cost-account mapping of H-13-T07).

## KPI register

One row per KPI. The **Numo9 default** columns describe what runs today; the **client** columns
are filled from the material (verbatim formula and source page). Symbols are the Formula Registry
input names; each is bound to a data source of the fixed catalogue (no free SQL — see
[Data sources](#data-sources)).

### Profitability

| KPI key (`kpi.inventory.…`) | Numo9 default formula | Inputs → data source | Unit · direction | Client name | Client formula (verbatim) | Source (document, page) | Differences / questions |
|---|---|---|---|---|---|---|---|
| `gross_margin_pct` | `(R - C) / R * 100` | R → `revenue`, C → `cogs` | % · higher is better | — | — | — | — |
| `contribution_margin_pct` | `(R - V) / R * 100` | R → `revenue`, V → `variable_costs` | % · higher is better | — | — | — | — |
| `gmroi` | `(R - C) / AI` | R → `revenue`, C → `cogs`, AI → `avg_inventory_value` | × · higher is better | — | — | — | Q2 |

### Efficiency

| KPI key (`kpi.inventory.…`) | Numo9 default formula | Inputs → data source | Unit · direction | Client name | Client formula (verbatim) | Source (document, page) | Differences / questions |
|---|---|---|---|---|---|---|---|
| `inventory_turnover` | `C / AI` | C → `cogs`, AI → `avg_inventory_value` | × · higher is better | — | — | — | Q1, Q2 |
| `dio` | `AI / C * N` | AI → `avg_inventory_value`, C → `cogs`, N → `days` | days · lower is better | — | — | — | Q1, Q2 |
| `sell_through_pct` | `U / (O + RU) * 100` | U → `units_sold`, O → `opening_units`, RU → `units_received` | % · higher is better | — | — | — | Q3 |

### Risk

| KPI key (`kpi.inventory.…`) | Numo9 default formula | Inputs → data source | Unit · direction | Client name | Client formula (verbatim) | Source (document, page) | Differences / questions |
|---|---|---|---|---|---|---|---|
| `stockout_rate_pct` | `S / T * 100` | S → `stockout_days`, T → `stock_days` | % · lower is better | — | — | — | Q4 |
| `break_even_units` | `F / ((R - V) / U)` | F → `fixed_costs`, R → `revenue`, V → `variable_costs`, U → `units_sold` | units · lower is better | — | — | — | Q5 |
| `margin_of_safety_pct` | `(R - F * R / (R - V)) / R * 100` | R → `revenue`, F → `fixed_costs`, V → `variable_costs` | % · higher is better | — | — | — | Q5 |

## Data sources

The catalogue of `numo9.kpis.sources` (H-13-T03). A client KPI that needs a figure not in this
list gets a **new catalogue entry** (a task with its own resolver and tests) — never a free query.

| Code | Unit | What it is |
|---|---|---|
| `revenue` | CAD | Revenue section of the profit and loss for the period (accounting book) |
| `cogs` | CAD | Cost of sales section of the profit and loss for the period |
| `item_revenue` | CAD | Net revenue of sales lines with an item (H-09 sales facts) |
| `item_cogs` | CAD | COGS of sales lines with an item (H-09 sales facts, cost corrections included) |
| `units_sold` | units | Net quantity of tracked stock sold (base units, net of returns) |
| `avg_inventory_value` | CAD | Average of the daily closing stock values over the period (H-10 snapshots) |
| `on_hand_value` | CAD | Closing stock value on the last day of the period |
| `opening_units` | units | Tracked stock on hand at the close of the day before the period |
| `units_received` | units | Receipts and assembly receipts in the period, net of reversals |
| `stockout_days` | item-days | Item × location days with nothing on hand, from the pair's first stocked day |
| `stock_days` | item-days | Item × location days counted for the stock-out rate |
| `days` | days | Calendar days in the period |
| `fixed_costs` | CAD | Net movement of the accounts mapped as fixed costs (n/a until mapped) |
| `variable_costs` | CAD | Cost of sales + net movement of the accounts mapped as variable costs |

## Open questions for the client

- **Q1** — Are turnover and DIO per period (as Numo9's default, matching H-10) or annualised?
- **Q2** — Average inventory: average of daily balances (Numo9) or (opening + closing) ÷ 2?
- **Q3** — Sell-through on units (Numo9) or on cost value?
- **Q4** — Stock-out rate on item-days (Numo9), on order lines that could not be filled, or on
  items out of stock at period end?
- **Q5** — Which accounts are fixed and which variable costs (cost-account mapping)?

## Loading procedure (H-13-T11)

Executed when the material arrives (see also `manage.py load_client_kpis --help`):

1. Fill the client columns of the KPI register above — name, verbatim formula, document and page
   — and answer the open questions. Get the page reviewed by the client.
2. Write the worked examples into `backend/tests/fixtures/analytics/client_kpis.yaml`: set
   `material.status: received`, `material.received_on`, the source of each case, its inputs and
   the expected result.
3. Add the client's formulas under `formulas:` in the same file (one entry per KPI: `kpi`,
   `expression` as written in the material, `source` = document and page, optional
   `effective_from` and `inputs`). Every input symbol must be bound to a data source of the KPI;
   a formula needing a figure outside the catalogue is refused — add the source as a task first.
   Check the file, then load it:

    ```
    python manage.py load_client_kpis tests/fixtures/analytics/client_kpis.yaml \
        --author <email> --approver <another person's email> --dry-run
    python manage.py load_client_kpis tests/fixtures/analytics/client_kpis.yaml \
        --author <email> --approver <another person's email>
    ```

    Each formula becomes a new version of its `kpi.inventory.*` key, validated by the Formula
    Registry (syntax, allowed functions, unknown variables, dry run), with the source note
    "Client formula — <document, page>", and is approved by the second person (approver ≠
    author, audited). Without `--approver` the drafts wait in the formula admin. `--organisation`
    / `--practice` load versions for one organisation or practice instead of the platform.
    Approved client versions win over the Numo9 default by the registry's resolution order; the
    tiles lose their "Default formula" badge.
4. Run `pytest tests/test_kpis_client_fixtures.py`: once `material.status` is `received`, the
   client cases are no longer expected to fail — each must match its worked example exactly.
   A case that does not match is a loading error (or a question for the client), never a
   tolerance change.
5. Record the client's review (date, reviewer) at the top of this page and replace the
   "not yet received" status.

## Finance KPIs (FN-05)

FN-05-T02 · Deliverable FN-05 (Loan & interest reports + finance KPIs). Same structure as the
inventory register above: group `finance`, keys `kpi.finance.*`, gated by the feature key
`finance.reports.read` (Finance product).

!!! warning "Client finance KPI material: not yet received"
    **Status on 2026-12-05: not yet received.** The client has not delivered any finance KPI list,
    formula or worked example (debt ratios, coverage, cost of debt, credit-terms ratios). Until it
    arrives:

    - the Finance group of the dashboard runs on the **Numo9 default** formulas below (seeded in
      the Formula Registry as "Numo9 default — replace with client formula", every tile with the
      "Default formula" badge);
    - the client columns are empty (—);
    - the client finance cases of `backend/tests/fixtures/analytics/client_finance_kpis.yaml` stay
      **xfail (strict)** (FN-05-T15); the default cases pass.

    Loading follows the [loading procedure](#loading-procedure-h-13-t11) with the finance fixture
    file (`load_client_kpis tests/fixtures/analytics/client_finance_kpis.yaml …`).

### What is needed from the client (finance)

1. The finance KPIs the client reports (name in English and French), e.g. debt-to-equity,
   debt-service coverage, interest coverage, cost of debt, current portion, discount ratios.
2. For each: the formula as written (document, page or sheet and cell), the meaning of each term
   — in particular what **debt** includes (loans only, or also lines of credit, shareholder loans,
   leases, accrued interest), what **equity** is (book equity at the period end or average), and
   whether **EBITDA** or **EBIT** is used for the coverage ratios.
3. One worked example per KPI (inputs and expected result) for the acceptance fixture.
4. Targets or alert levels (they become organisation thresholds).

### KPI register (finance)

#### Leverage

| KPI key (`kpi.finance.…`) | Numo9 default formula | Inputs → data source | Unit · direction | Client name | Client formula (verbatim) | Source (document, page) | Differences / questions |
|---|---|---|---|---|---|---|---|
| `debt_to_equity` | `TD / E` | TD → `total_debt`, E → `equity` | × · lower is better | — | — | — | FQ1, FQ2 |
| `current_portion_ratio_pct` | `CD / TD * 100` | CD → `current_debt`, TD → `total_debt` | % · lower is better | — | — | — | FQ1 |
| `average_cost_of_debt_pct` | `IE / AD * 365 / N * 100` | IE → `interest_expense`, AD → `average_debt`, N → `days` | % (a year) · lower is better | — | — | — | FQ3 |

#### Debt service

| KPI key (`kpi.finance.…`) | Numo9 default formula | Inputs → data source | Unit · direction | Client name | Client formula (verbatim) | Source (document, page) | Differences / questions |
|---|---|---|---|---|---|---|---|
| `dscr` | `EB / DS` | EB → `ebitda`, DS → `debt_service` | × · higher is better | — | — | — | FQ4 |
| `interest_coverage` | `EB / IE` | EB → `ebitda`, IE → `interest_expense` | × · higher is better | — | — | — | FQ4 |

#### Credit terms

| KPI key (`kpi.finance.…`) | Numo9 default formula | Inputs → data source | Unit · direction | Client name | Client formula (verbatim) | Source (document, page) | Differences / questions |
|---|---|---|---|---|---|---|---|
| `discounts_captured_pct` | `DC / DA * 100` | DC → `discounts_captured`, DA → `discounts_available` | % · higher is better | — | — | — | — |
| `forgone_discount_cost_pct` | `(d / (1 - d)) * (365 / W) * 100` | d → `missed_discount_rate`, W → `missed_credit_days` | % (a year) · lower is better | — | — | — | FQ5 |

### Data sources (finance)

Registered by FN-05 in the same fixed catalogue (`numo9.finance.kpis`, FN-05-T10); computed for
the period of the organisation in the accounting book unless stated.

| Code | Unit | What it is |
|---|---|---|
| `total_debt` | CAD | Closing balance of the borrowed loans' loan accounts at the period end (loan continuity, FN-05-T03) |
| `current_debt` | CAD | Current portion of the borrowed loans at the period end (principal due within 12 months; lines of credit and current accounts in full) |
| `average_debt` | CAD | (Total debt the day before the period + total debt at the period end) ÷ 2 |
| `equity` | CAD | Total equity at the period end: assets − liabilities (equity accounts, retained and current-year earnings) |
| `ebitda` | CAD | Net income + income taxes + amortization + interest expense for the period, from the mapped accounts (P&L sections, the amortization sub-type and the interest accounts below) |
| `interest_expense` | CAD | Net movement of the interest expense accounts: the borrowed loans' interest accounts and the credit-terms interest expense and penalty accounts (FN-04 mapping) |
| `debt_service` | CAD | Principal (extra included) + interest of the loan payments posted in the period (borrowed loans), plus statement interest |
| `discounts_captured` | CAD | Early-payment discounts taken on bills paid in the period (FN-04 analytics, purchases) |
| `discounts_available` | CAD | Discounts captured + discounts missed in the period (purchases) |
| `missed_discount_rate` | ratio | Average discount rate of the bills whose discount was missed in the period, weighted by the discount missed (2 % → 0.02) |
| `missed_credit_days` | days | Average days between the end of the discount window and the due date of those bills, weighted the same way |
| `days` | days | Calendar days in the period (H-13) |

### Open questions for the client (finance)

- **FQ1** — Which balances are **debt**: loans only (Numo9: every borrowed loan of the register,
  lines of credit and shareholder loans included), or also leases, overdrafts, accrued interest?
- **FQ2** — Equity at the period end (Numo9) or the average of opening and closing?
- **FQ3** — Cost of debt on average debt (opening + closing) ÷ 2 (Numo9) or on daily balances;
  annualised by 365 ÷ days (Numo9)?
- **FQ4** — EBITDA (Numo9) or EBIT for the coverage ratios; debt service including or excluding
  interest-only payments on lines of credit?
- **FQ5** — The cost of forgone discounts as one weighted figure (Numo9) or per supplier term?


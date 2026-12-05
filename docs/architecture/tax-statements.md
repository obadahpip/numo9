# Tax-purpose statements (K-08)

The income statement and balance sheet **for tax purposes**: the tax book's statements (K-07,
[ADR-0008](../adr/0008-two-book-model.md)) with CCA instead of amortization and non-deductible
amounts removed, the income tax computed by the corporate tax computation (G-08,
[Corporate tax computation](corporate-tax.md)), capital assets at UCC (I-03) and the loss
carry-forward — alone or side by side with the accounting book. Lives in `numo9.corptax`
(additive to G-08); the presentation and the explanation strings are in
`docs/specs/tax-statements.md`.

| Module | What it does |
|---|---|
| `statements` | The layouts (`IS_LAYOUT`, `BS_LAYOUT`: sections by C-01 sub-type, computed lines, totals), `render()` (rows in layout order), the two K-01 report definitions `tax_income_statement` / `tax_balance_sheet` (category `tax`, feature `tax.corporate.read`, permission `tax.corporate.view`, params `tax_year`, `view`), their PDF template registration |
| `statement_builder` | `build(org, report_id, tax_year, view)` → `TaxStatement` (rows + extras): income figures per book, Schedule 1 groups with their accounts, the income-tax line, the balance sheet with the income tax added, UCC, loss carry-forward, staleness, the "no CCA claim" warning |
| `statement_side` | Side by side (`merge_side_by_side` of K-07) and the per-line reconciliation assertion |
| `statement_explanations` | Plain-language label + sentence per Schedule 1 category, balance-sheet reason and computed line |
| `statements_api` | `GET /api/v1/o/<org>/reports/tax-statements/{is,bs}` and `…/export`, `statement_body`, `export_body` |
| `feed` (additions) | `tax_line()`, `loss_carry_forward()` — what K-08 reads from G-08 and the loss table |

## Rules

- **Tax year.** `tax_year` is the calendar year the tax year ends in; dates come from G-08
  `year_dates` (the CCA claim set's dates, a short first year from the tax profile, else the
  financial year). The API requires it; the generic K-01 runner defaults to the current year.
- **Income statement.** The tax column is the tax book's income statement for the year; *net
  income for tax* is its net income (= K-07 tax NI). The accounting column (side by side) is the
  accounting book's, booked income taxes included above net income — exactly where T2 Schedule 1
  starts (line 101 adds the provision back). Income tax = `feed.tax_line(...).amount` (tax column
  only); net income after tax = net income for tax − income tax.
- **Income-tax line.** The latest **confirmed** G-08 version; without one, the latest draft,
  labelled "Income tax — draft estimate" (warning `tax_statements.draft_estimate`); without any,
  0.00 (info `tax_statements.no_computation`).
- **Balance sheet.** The provision is accounting-book only, so the tax column adds back what the
  accounting book holds: current income tax payable = the G-08 payable account (default 2150) +
  the year's income tax + earlier years' provisions; current-year earnings after tax and retained
  earnings are reduced by the same amounts — the tax balance sheet balances whenever the tax book
  does (error `tax_statements.bs_out_of_balance` otherwise).
- **UCC.** Capital asset accounts (fixed asset, accumulated amortization, intangible) are shown in
  the tax column as one line per CCA class at the Schedule 8 closing UCC (`schedule8_feed`); the
  tax-book carrying amount no pool holds is "Carrying amount not in a CCA pool" (warning
  `tax_statements.ucc_difference`); `ucc_reconciliation` bridges NBV → UCC.
- **Reconciliation.** Side by side, every line satisfies accounting + adjustments = tax, and each
  adjustment equals its independent explanation (Schedule 1 categories per account, the Schedule 1
  total on net income for tax, the G-08 tax on the income-tax line, one-book lines on balance
  sheet accounts) — otherwise error `tax_statements.unreconciled` and a
  `reports.integrity_failed` event.
- **Out of date.** `extras.stale` from the feed's reasons (`ledger` — the ledger version moved on
  since G-08 computed, `cca`, `marked`, `newer_draft`); warning `tax_statements.stale`.
- **Loss carry-forward.** `feed.loss_carry_forward`: each loss year ≤ the tax year with what was
  applied as at its end (later confirmed computations' applications given back), remaining,
  expiry (data rule) and the total available; a loss of the year not on the table yet is
  `pending`.
- **No CCA claim yet.** Amortization added back with no CCA in the tax book and the claim not
  posted → warning `tax_statements.no_cca_claim`.

## API

`GET reports/tax-statements/is|bs?tax_year=&view=tax|side_by_side[&layout=<id>]` → the report body
(`report`, `params`, `columns`, `rows`, `totals`, `alerts`, `header`, `notes`) plus `tax_year`,
`tax_line`, `stale`, `explanations`, `loss_carry_forward`, `links`, `reconciled`; IS:
`adjustments`, `schedule1`; BS: `income_tax`, `ucc_reconciliation`. `…/export?file=pdf|xlsx`
→ the same body as a file (statement PDF template: Letter, 1 in margins, display and legal name;
XLSX with `=SUM` totals), side-by-side explanation rows, the balance sheet's blocks and the
notices as notes. 400 `reports.param.*` / `reports.export.format`, 402 without Tax, 403 without
`tax.corporate.view`. No new feature keys, permissions or migrations.

## Screens

`/o/<org>/reports/tax-statements/<income-statement|balance-sheet>/<year>[?view=side_by_side]`
(`frontend/src/reports/tax-statements`): wireframes K-08.1 – K-08.4 in
[Wireframes](../design/wireframes.md). The K-01 runner's `tax-income-statement` /
`tax-balance-sheet` slugs open it.

## Tests

`backend/tests/test_tax_statements_*.py` (layouts, income, tax line, balance, UCC, losses, side by
side, explanations, stale, API, export with PDF text snapshots, T2 fixture end to end, short /
loss year — the last two with the `compliance` marker), `frontend/src/reports/tax-statements/
TaxStatements.test.tsx`, `frontend/e2e/tax-statements.spec.ts`.

# Corporate tax computation (G-08)

App `numo9.corptax`. Reads the two books (K-07, [ADR-0008](../adr/0008-two-book-model.md)), the
CCA claim and its loss carry-forward table (I-03), and posts the provision journal to the
accounting book through the posting engine (C-02, caller `corporate_tax`).

| Module | What it does |
|---|---|
| `models` | `CorporateTaxRate` (platform data, effective-dated), `TaxProfile` + `ProvinceAllocation`, `TaxComputation` + `TaxComputationVersion` (confirmed = immutable: model guard and the `corptax_version_immutable` trigger), `InstalmentPayment`, `RateProposal` |
| `data/corporate_tax_rates_ca.json` | Seeded 2026 rates and limits with sources (client to confirm) and the data rules (loss carry-forward 20 years, balance-due months, instalment threshold and quarterly test) |
| `rates` | Seed (idempotent, post-migrate), `period_rate` — exact day-weighted rate and limit over a year, refuses a day without a rate |
| `steps` | Steps 1–8 as pure functions (no database) |
| `figures` | Steps 1–3's inputs: K-07 `schedule1`, own provision excluded, unposted CCA claim as a pending deduction |
| `computation` | `gather` — every input + steps → snapshot, step JSON, totals |
| `versions` | `compute` (new draft version only when something changed), `staleness`, `mark_stale`, I-03 `cca_claims_changed` listener, `diff` |
| `provision` | `preview` / `confirm` — provision journal (difference on reconfirm), loss table, audit |
| `feed` | **What K-08 reads** (below) |
| `api`, `rates_api` | `/api/v1/o/<org>/tax/corporate/…` and `/api/v1/platform/tax/…` |

## Staleness

A computation records the ledger version (`numo9.reports.cache.ledger_version`) and the CCA data
version it was last computed at. It is out of date when the current ledger version differs, the
CCA claim moved on, or an input (profile, allocations, instalments) was saved since. Confirming
stores the ledger version taken *after* its provision journal is posted, so a confirmed
computation is not made stale by its own provision; the provision is accounting-book only and
excluded from step 1, so a recompute after confirming gives the same version.

## Feed for K-08 (tax-purpose statements)

K-08 calls `numo9.corptax.feed` and nothing else:

```python
from numo9.corptax.feed import confirmed_tax, is_stale

found = confirmed_tax(organisation, tax_year)   # ConfirmedTax | None
if found is None or found.stale:
    ...  # label the income-tax line "draft" / out of date (K-08-T04, T10)
found.income_tax            # total current income tax (federal + provincial): the income-tax line
found.current_tax_payable   # total − instalments and credits paid (negative = receivable)
found.ledger_version        # the ledger version the confirmed figures belong to
found.stale_reasons         # () | ("ledger", "cca", "marked", "newer_draft")
is_stale(organisation, tax_year)  # True without a confirmed version or when anything moved on
```

K-08 also reads two additions (K-08-T04, T07): `tax_line(organisation, tax_year)` — the
income-tax line (the confirmed version, else the latest draft, else 0.00) with the computation
summary and staleness — and `loss_carry_forward(organisation, tax_year)` — the losses carried
forward as at the year end. See [Tax-purpose statements](tax-statements.md).

`ConfirmedTax` also carries the year's dates, the version number, who confirmed it and when,
federal and provincial tax, taxable income, net income for tax, the instalments paid and the sum
of the provision journals posted for the year (equal to `income_tax` after every confirmation).
Both functions run inside or outside the organisation's context and never write.

## Compliance fixtures

`backend/tests/fixtures/compliance/t2/*.yaml` — the T2 fixture (`ccpc_on_basic`) and short year,
multi-province, non-CCPC, loss application and loss year. Each holds the corporation, its ledger,
losses and instalments and the expected result worked by hand per step; `verification.status` is
`pending_client_verification` until the client's accountant verifies the figures.

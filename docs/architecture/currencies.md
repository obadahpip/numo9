# Currencies and exchange rates

Multi-currency foundation (R-01) and foreign documents with exchange gains and losses (R-02). Code: `backend/numo9/currencies/`; screens:
`frontend/src/currencies/`; guide: [Currencies and exchange rates](../user-guide/currencies-and-exchange-rates.md).

## Data

| Model | Kind | What |
|---|---|---|
| `Currency` | platform data | ISO 4217 list (code, English/French name, decimals), seeded from `data/iso4217.json` |
| `FeedRate` | platform data | published daily rate: 1 unit of `currency` in CAD, 10 decimals, per `provider` (`boc`) and date |
| `OrgCurrency` | organisation | a foreign currency the organisation turned on (never the base) |
| `ExchangeRate` | organisation | the organisation's own rate for a day — `manual` (reason required, database check) or `import` |

Feed rates are stored **once for every organisation** (they are the same for everyone); the
organisation table holds only what the organisation itself entered or imported. Details:
[data dictionary](../reference/data-dictionary.md#currencies).

## Feed

`providers.RateProvider` (`fetch(start, end)` → published rates, `RateFeedError` when the feed
can't be read) with the Bank of Canada Valet adapter (`FX_RATES_DAILY`, series `FX<CUR>CAD`).
The nightly job `numo9.currencies.fetch_rates` (beat 22:13 UTC, after the 16:30 ET publication)
re-reads the last 7 days (missed nights, revised rates), idempotently. Failures are retried by the
job runtime with backoff; only the last try emits `currencies.fx_feed.failed` (structured error →
Sentry), so a feed that stays down alerts once. S-04 turns that event into an alert rule.

## Resolution

`rates.resolve_rate(organisation, from, date, to=base)`:

1. same currency → 1;
2. the organisation's `manual` rate of the day, then `import` (a rate entered the other way round
   is inverted);
3. the feed: as published (foreign → CAD), inverted (CAD → foreign), or the cross rate through CAD
   of the same day;
4. no rate on the date → the latest earlier day with one, at most 10 days back (flagged
   `is_fallback`); nothing → `RateMissing` (`currencies.rate.missing`).

Derived rates are rounded half-up to 10 decimals. `exchange-rates/resolve` returns the result with
the header label ("1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)").

## Rules

- **Base currency** (`OrganisationSettings.base_currency`, CAD by default) changes only before the
  first posted journal (`base.change_base_currency`; `OrganisationSettings.clean` applies the same
  rule to any save) — `currencies.base.locked` names the first posted journal.
- **Overrides** (`overrides.set_manual_rate`) need a reason and an enabled currency; they are
  audited twice: the row's field diff and `currencies.rate.overridden` with the replaced rate.
- **Document currency** (`defaults.document_currency`): chosen currency (base or enabled) → the
  document's own when edited → the contact's when the organisation has it → the base.
- A foreign document is approved only with a rate for its date (`currencies.rate.missing`
  otherwise) — never posted unconverted (R-02).

## API and access

`/api/v1/o/<org>/currencies`, `currencies/<code>`, `currencies/base`, `exchange-rates`,
`exchange-rates/<id>`, `exchange-rates/resolve`. Permissions `accounting.currencies.view` /
`.manage`; feature keys `accounting.multi_currency.read` / `.write` (Accounting, gap-11).

## Foreign documents and exchange (R-02)

**Ledger amounts.** `debit` / `credit` of every journal line are always the base currency (CAD);
a line of a foreign document also keeps `currency`, `foreign_amount` (signed like the line) and
`exchange_rate` (R-02-T01). Validation (`ledger.journal.foreign_*`), the posting service,
reversals and recode re-posts carry them; the trial balance never reads them.

**Conversion** (`conversion.py`, R-02-T02): `to_base` = amount × rate rounded half to even;
`convert_lines` converts lines and books the cent difference between the lines and the converted
total (the control line) on the Rounding account (6900), per book. A document's posting preview
(`documents.posting._converted`) converts each line's net and tax component by component, so tax
control lines equal the converted tax lines (G-05), and sets AR / AP to the converted total
(R-02-T03). Documents store their rate at approval (`fix_rate_or_refuse`: typed rate, else the
resolver's).

**Realised exchange** (`sales/fx.py`, `purchases/bill_payments.py`, R-02-T04/T05/T08): a
settlement relieves the receivable / payable at the document's rate — or, when it closes the
document, by whatever CAD it still carries — and the difference with the CAD the money carried
(payment, credit, credit note rate) posts to FX gain or loss (4520): inside the payment's journal,
or in an exchange journal of its own for later applications, reversed when the allocation is
removed. A cross-currency payment (USD document, CAD bank) passes through the currency's
exchange clearing bank account (`banking/fx.py`), which nets to zero in the same journal. Refunds
of foreign credits post at the CAD the credit carried. A revision re-posts the invoice at its
stored rate and never touches the payments' journals; an excess released to a customer credit
leaves at the CAD it relieved.

**Foreign bank accounts** (R-02-T06): spend / receive money converted at the rate of the date;
`banking.fx.foreign_balance` gives the balance in the account's currency next to the CAD ledger
balance.

**Unrealised exchange** (`revaluation.py`, R-02-T07): `preview(org, date)` groups the AR / AP
control lines by contact and currency, and foreign bank accounts' lines, and restates their
foreign balance at the date's rate; `post_revaluation` posts exactly those rows as an Adjusting
journal with `auto_reverse_on` = day 1 of the next month (C-03 job) and keeps an `FxRevaluation`.

**Consistency.** `sales.ledger_check` compares AR in CAD with what the documents carry in CAD;
`tests/test_fx_revision.py` (Hypothesis) and the fixture suite
(`tests/fixtures/compliance/fx_2026.yaml`) keep it whole.

**Documents and reports.** PDFs print foreign amounts with their code ("USD 1,000.00"), every
amount when `documents_show_currency_code` is on (R-02-T09). Reports: `fx_gain_loss` (realised /
unrealised, journal by journal) and the aged reports' `currency` parameter (one currency in that
currency; empty: all in CAD at document rates) (R-02-T11).

**API.** `fx-revaluations` (list, `preview?date=`, POST `{date}`, detail); `PATCH currencies
{show_currency_code}`; `exchange_rate` on invoices, bills and payments received; `currency` and
`bank_amount` on payments received; `currency_balance` on bank accounts.

**Known limits.** Transfers between bank accounts of different currencies are still refused;
cross-currency refunds are refused (`currencies.refund.currency`); a supplier credit applied to
a foreign bill is relieved at the bill's rate without a realised difference; approval limits and
credit limits compare document-currency totals.

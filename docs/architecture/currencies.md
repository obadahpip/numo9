# Currencies and exchange rates

Multi-currency foundation (R-01). Code: `backend/numo9/currencies/`; screens:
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
- Until R-02 posts foreign documents with their rate and FX gains/losses, approving an invoice or
  bill outside the base currency is refused (`sales.invoice.foreign_currency`,
  `purchases.bill.foreign_currency`).

## API and access

`/api/v1/o/<org>/currencies`, `currencies/<code>`, `currencies/base`, `exchange-rates`,
`exchange-rates/<id>`, `exchange-rates/resolve`. Permissions `accounting.currencies.view` /
`.manage`; feature keys `accounting.multi_currency.read` / `.write` (Accounting, gap-11).

# @numo9/i18n-format

Locale formatting for the web app and the mobile apps on `Intl.*` (X-01-T07,
[ADR-0021](../../docs/adr/0021-i18n-architecture.md)) — the same functions, names and output as the
backend's `numo9.i18n.fmt` (Babel):

|                                                | en-CA               | fr-CA                |
| ---------------------------------------------- | ------------------- | -------------------- |
| `money("1234.56", l)`                          | `$1,234.56`         | `1 234,56 $`         |
| `money("-1234.56", l, { accounting: true })`   | `($1,234.56)`       | `(1 234,56 $)`       |
| `decimal("1234.5", l)` / `percent("0.125", l)` | `1,234.5` / `12.5%` | `1 234,5` / `12,5 %` |
| `date("2026-11-07", l, { style: "long" })`     | `November 7, 2026`  | `7 novembre 2026`    |
| `time("16:33", l)`                             | `4:33 p.m.`         | `16 h 33`            |

`i18n_format_cases.json` is the shared fixture: Vitest (`src/index.test.ts`) and pytest
(`backend/tests/test_i18n_format_cases.py`) both run every case. Add a case there whenever a
format changes, never on one side only.

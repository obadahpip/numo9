# Sheets ledger functions (spec)

L-02 · the spreadsheet functions that pull **live ledger values** into a working paper, with a
`book` argument (ADR-0008, two books). They extend the [sheets formula language](sheets-formula-language.md)
(§7 "server-only" functions): the **server** evaluates them (`numo9.sheets.ledger_functions`),
the browser shows the value the server computed (`v`) and never evaluates them itself.

## 1. Signatures

| Function | Value | Arguments |
|---|---|---|
| `GL(account, from, to, [book])` | The **movement** of the account(s) from `from` to `to` (both included): Σ debits − Σ credits of the posted lines dated in the range | `account` — a code (`"5000"`) or a code range (`"5000:5999"`); `from`, `to` — dates |
| `GLBAL(account, date, [book])` | The **balance** of the account(s) at the end of `date`: Σ debits − Σ credits of every posted line dated on or before it | as GL |
| `TB(account_range, date, [book])` | The **trial balance** of the accounts in the range at `date`: the sum of their trial-balance rows (`numo9.ledger.trial_balance`), so a lead-schedule total ties to the Trial Balance report of the same book. `"*"` = every account (always 0: a ledger balances) | `account_range` — a code range, a single code or `"*"` |
| `GLTAX(code, from, to)` | The **tax** posted with a tax code from `from` to `to`: Σ `tax` of the posted tax lines (G-05) dated in the range — reversals included, so a revised document counts once | `code` — a tax code key (`"sales.ON.standard"`) or a tax (`"gst_hst"`, `"qst"`, `"pst"`) |
| `ASSETNBV(type, date, [book])` | The **net book value** of the fixed assets of a type at `date` | `type` — an asset type name (`"Computer equipment"`), `"*"` = every type; in the tax book also a CCA class (`"8"`, `"Class 10.1"`) |

**Sign.** Every ledger amount is **debit-positive** (debit − credit), the trial balance's rule:
an expense or asset balance is positive, revenue, liabilities and equity are negative. Write
`=-GL("4000", …)` to show revenue as a positive number. GLTAX keeps the tax lines' document sign
(tax collected on sales positive, tax paid on purchases positive).

**Values** are numbers rounded to the cent (2 decimals, exact `Decimal` sums converted once).

## 2. Arguments

- **account** — text; a number is read as its text form (`GL(5000, …)` = `GL("5000", …)`), so a
  column of codes can be referenced (`=GL(A5, …)`). A **range** `"low:high"` takes every account
  whose code is between the two, inclusive — compared as numbers when both ends and the code are
  digits only, otherwise as text (case ignored). Spaces around codes are ignored. A range that
  matches no account is `0`. A single code that matches no live account is `#N/A`.
- **dates** — a date serial (a cell with the `date` format, `=DATE…` results, 46022 = 2025-12-31)
  or ISO text `"2026-12-31"`. Anything else — and a date before 1900 or after 9999 — is `#VALUE!`;
  `from` after `to` is `#VALUE!`.
- **book** — `"accounting"` (the default, also when the argument is empty), `"tax"` or `"both"`,
  case ignored. Other text is `#VALUE!`.
  - *accounting* — lines with book ∈ {both, accounting}; *tax* — lines with book ∈ {both, tax}
    (`numo9.ledger.balances.line_books`);
  - *both* — only the lines common to the two books (line book `both`): the amount before any
    book-only adjustment, the same in either book.
  - A tax book with no tax-only lines yet is identical to the accounting book (ADR-0008: a
    book-tax difference is posted only when it exists), so the tax book is never "empty".
  - `ASSETNBV` in the *accounting* book is the register's NBV (closing cost − closing accumulated
    amortization of the I-02 continuity, which ties to the GL); in the *tax* book it is the
    **closing UCC** of the CCA class (I-03 pools) of the last tax year that ended on or before
    `date` (an asset type stands for its default CCA class); `"both"` is `#VALUE!`. No CCA pool
    yet for that class and date → `#N/A`.
- **code** (GLTAX) — matched exactly against the posted tax lines' code (case ignored); the three
  tax names sum every component of that tax. A code never posted is `0`.

Wrong number of arguments → `#ERROR!` (spec §2).

## 3. Errors

| Value | When |
|---|---|
| `#VALUE!` | A date that isn't a date, `from` after `to`, an unknown book, `"both"` for ASSETNBV, an empty account |
| `#N/A` | A single account code, asset type or CCA class that doesn't exist; no CCA pool for the date; evaluated outside the server (no ledger context) |
| `#NOACCESS` | The person may not see the figure: an account the person can't see (any account of a range), GLTAX without `tax.returns.view` (*See GST/HST returns*), ASSETNBV without `assets.view` (*See fixed assets*, accounting book) / `tax.cca.view` (*See the CCA schedule*, tax book). Formulas using such a cell get `#NOACCESS` too (errors propagate) |
| errors of the arguments | An error in an argument propagates (spec §3) |

`#NOACCESS` is a Numo9 error (not an Excel one); XLSX export (L-04) writes it as text.

**Who sees what.** Ledger figures need the permission *See the chart of accounts and account
balances* (`accounting.accounts.view`); without it every account is hidden. Further rules can hide
single accounts (`numo9.sheets.ledger.register_visibility`, e.g. payroll accounts when the payroll
permissions arrive). Values are computed **for the person who reads the sheet**: opening a tab,
refreshing and polling evaluate with the reader's permissions; stored cached values are never
shown to someone else as such.

## 4. Account references survive a renumber

A code written in a formula (`GL("5000", …)` — a text literal as the first argument of GL, GLBAL
or TB) is stored **by account id**: the server adds `a` to the stored cell —
`{"f": "=GL(\"5000\",…)", "a": {"5000": "<account public id>"}, "v": 1234.5}` — when the cell is
saved. Evaluation resolves the code through `a` first, so renumbering account 5000 to 5010 (C-01)
keeps the cell's value, even if another account later takes code 5000. When a tab is read, the
formula is **shown with the account's current code** (`"5010"`), and `a` follows. Codes in
ranges, and codes that come from other cells (`GL(A5, …)`), are looked up by their current code.

## 5. Evaluation, refresh and cache

- **One request per refresh**: `POST /api/v1/o/<org>/sheets/<id>/refresh` recalculates every tab
  of the workbook with live ledger values, stores the formula values and returns them with the
  ledger version. Opening a tab evaluates too (values refresh on open).
- **One query per book**: before evaluating, the server collects the accounts the formulas name
  (literal codes and the codes in referenced cells) and loads their posted lines grouped by
  account and date in one grouped query per book, on the reporting replica (S-06); every
  GL / GLBAL / TB is then answered from memory. Accounts found only during evaluation are loaded
  on demand.
- **Cache**: each function result is cached under (organisation, function, arguments, book,
  **ledger version** — `numo9.reports.cache.ledger_version`: any posting, reversal or chart change
  makes a new version, so a stale value is never served). Permission checks run before the cache.
- **Stale indicator**: the browser keeps the ledger version its values were computed at and asks
  `GET …/sheets/<id>/ledger-status?version=…`; when the ledger changed (a journal was posted) the
  ledger cells are marked stale until **Refresh all**.
- **Drill-down**: a cell whose formula is one GL / GLBAL / TB call opens the *Account
  transactions* report for that account, period and book.

## 6. Tests

`backend/tests/test_sheets_ledger_*.py` pin every row of §1 – §5 on a ledger fixture (two books,
reversals, renumber, restricted person, 500-cell refresh time) and the deliverable acceptance: a
lead schedule in the tax book equals the tax-book trial balance.

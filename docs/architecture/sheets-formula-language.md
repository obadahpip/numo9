# Sheets formula language (spec)

L-01 · the one specification both formula engines implement — the TypeScript engine in the browser
(`frontend/src/sheets/engine/`) and the Python engine on the server
(`backend/numo9/sheets/formula/`). Decision and alternatives: [ADR-0013](../adr/0013-sheets-grid-and-formula-engine.md).

**Parity rule.** Every behaviour below is pinned by vectors in
`backend/tests/fixtures/sheets/formula_vectors.json`, which both test suites read
(`backend/tests/test_sheets_formula_vectors.py`, `frontend/src/sheets/engine/vectors.test.ts`).
Changing the language = change this page, add vectors, change both engines, in one pull request.

## 1. Cells and their stored form

A worksheet's cells are one sparse JSON object keyed by the cell address (`"B3"`); absent keys are
blank cells. A cell is either a **scalar** — a literal value — or an **object**:

| Form | Meaning |
|---|---|
| `1234.5`, `"Rent"`, `true` | A literal number, text or boolean. Text is always literal, even if it starts with `=` |
| `{"f": "=SUM(B1:B9)", "v": 42}` | A formula (`f`, always starting with `=`) and its cached value (`v`, written by the server) |
| `{"v": 1234.5, "z": "currency"}` | A literal with a number format `z` (`general`, `number`, `currency`, `percent`, `date`, `text`) |
| `{"v": 3, "c": {"text": "Check with client", "by": "A. Nguyen", "at": "2026-12-03T14:02:00Z"}}` | A literal with a comment `c` |
| `{"f": "=GL(\"5000\",…)", "a": {"5000": "<account id>"}, "v": 12.5}` | A ledger formula with the accounts it names by id (`a`, written by the server — [ledger functions §4](sheets-ledger-functions.md#4-account-references-survive-a-renumber)) |

`f`, `v`, `z` and `c` combine freely; an object without `f` and without `v` is a blank cell that
only carries a format or a comment. Cached values (`v` of a formula) and vector expectations encode
values as JSON numbers, strings and booleans, and errors as `{"error": "#DIV/0!"}` (`#CIRC` adds
`"path"`).

Limits per worksheet: **10,000 rows × 200 columns** (`A1` … `GR10000`). Dates are numbers (serial
days since 1899-12-30, as in Excel: 2026-01-01 = 46023) shown through the `date` format.

## 2. Grammar

A formula is `=` followed by one expression. Whitespace between tokens is ignored.

| Token | Form |
|---|---|
| Number | `12`, `12.5`, `.5`, `1e3`, `1.5E-2` |
| Text | `"Rent ""office"""` — double quotes, `""` is one quote |
| Boolean | `TRUE`, `FALSE` (any case) |
| Error | `#DIV/0!`, `#VALUE!`, `#REF!`, `#NAME?`, `#N/A`, `#NUM!` |
| Cell | `B3`, `$B$3`, `b3` — 1 to 3 column letters, then the row; `$` is accepted and ignored by evaluation |
| Range | `A1:B9` (corners in any order: `B9:A1` = `A1:B9`) |
| Tab prefix | `Rates!A1`, `Rates!A1:B9`, `'Lead schedule'!C4` — quoted with `'`, `''` is one quote; tab names match case-insensitively |
| Function call | `NAME(arg, arg, …)` — an empty argument (`IF(A1,,1)`) is a blank value |
| Operators | `+ - * / ^ & = <> < > <= >=`, prefix `+ -`, postfix `%`, parentheses |

Precedence, highest first (Excel's): `:` (range) · prefix `-`/`+` · `%` · `^` · `*` `/` · `+` `-` ·
`&` · comparisons. Binary operators are left-associative (`2^3^2` = 64); prefix minus binds tighter
than `^` (`-2^2` = 4).

Not supported (they are formula errors, `#ERROR!`): names other than functions and booleans,
whole-column/row references (`A:A`), 3-D references (`Tab1:Tab3!A1`), array constants `{1,2}`,
array formulas and spills. A formula that does not parse is `#ERROR!`; an unknown function is
`#NAME?`; a function called with the wrong number of arguments is `#ERROR!`.

## 3. Values and coercion

Values: **number** (IEEE-754 double), **text**, **boolean**, **blank** (an empty cell),
**error**. A reference to one cell gives that cell's value; a range gives a rectangle of values that
only functions can take — anywhere else a one-cell range is its value and a larger range is
`#VALUE!`.

| To number | To text | To boolean |
|---|---|---|
| number → itself; `TRUE`/`FALSE` → 1/0; blank → 0; text → its number if it matches `^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$` after trimming spaces, else `#VALUE!` | text → itself; number → §4 text form; `TRUE`/`FALSE` → `"TRUE"`/`"FALSE"`; blank → `""` | boolean → itself; number → ≠ 0; blank → `FALSE`; text `"TRUE"`/`"FALSE"` (any case) → the boolean, other text `#VALUE!` |

**Errors propagate**: an operator or function that needs a value and gets an error returns that
error — the left operand's first, then the right's; arguments left to right; range cells row by
row.

**Arithmetic** `+ - * /`, `^` and `%` (÷ 100) convert both sides to numbers. Division by 0 is
`#DIV/0!`. For `^`: `0^0` is `#NUM!`, `0^` a negative power is `#DIV/0!`, a negative base with a
non-integer power is `#NUM!`. Any result that is not finite (overflow) is `#NUM!`.

**`&`** joins the text forms.

**Comparisons** `= <> < > <= >=`: a blank side takes the other side's type (0, `""` or `FALSE`;
two blanks are equal). Different types order **number < text < boolean** (so `"1"=1` is `FALSE`).
Numbers compare numerically, text **case-insensitively** (both sides lower-cased, then by code
unit), `FALSE < TRUE`.

## 4. Numbers: precision, rounding, text form

- **15 significant digits.** Arithmetic runs on full doubles (`+ − × ÷` are bit-identical in
  both languages; `=1/3*3` is 1). The **15-significant-digit form** — rounded half away from zero
  (JavaScript `Number(x.toPrecision(15))`; Python
  `Context(prec=15, rounding=ROUND_HALF_UP).create_decimal_from_float(x)`) — is used for a
  formula's **final value**, for **both sides of a number comparison** (also inside SUMIF,
  VLOOKUP and XLOOKUP) and for the text form; `-0` becomes `0`. So `=0.1+0.2` is exactly `0.3`
  and `=0.1+0.2=0.3` is `TRUE`, as in Excel. A result that overflows is `#NUM!`.
- **ROUND** works on the decimal digits of that 15-digit value, half away from zero
  (`ROUND(2.675, 2)` = 2.68, `ROUND(-2.5, 0)` = -3).
- **Text form of a number** (used by `&`, text comparisons and the `general` format): the 15-digit
  value with trailing zeros removed; positional when the decimal exponent *e* (of `d.ddd × 10^e`)
  is −10 < *e* < 15 (`1234.5`, `0.000123`, `-0.5`), otherwise scientific `1.5E+15`, `1.2E-10`
  (mantissa without trailing zeros, exponent sign and at least two digits).

## 5. References, tabs and the final value

- A reference outside 10,000 × 200 or to a tab that does not exist (renamed away or deleted) is
  `#REF!`. Renaming a tab rewrites the formulas that name it (server, L-01-T13).
- A formula's **final value**: a blank becomes `0` (`=A1` with A1 empty shows 0), a one-cell range
  its value, a larger range `#VALUE!`.

## 6. Circular references

Before evaluating, both engines build the static dependency graph (every cell a formula names,
ranges expanded, across tabs) and find its strongly connected components (Tarjan, iterative). Every
cell on a cycle (a component of two or more cells, or a cell that names itself — also inside a
range or a lazy `IF` branch) gets the error **`#CIRC`** with its **cell path**: the shortest cycle
from the cell back to itself, found breadth-first with neighbours tried in tab order, then row, then
column. Addresses on the cell's own tab are written `B1`, others `Tab!B1`; e.g. A1 = `=B1`,
B1 = `=A1` gives A1 `{"error": "#CIRC", "path": ["A1", "B1", "A1"]}`. A cycle of more than **10
steps** is shown by its first 10 steps, `"…"` and the cell again (`A1, A2, …, A11, "…", A1`), so
a 10,000-cell ring stays fast. A formula that only *uses* a cell on a cycle gets the `#CIRC` error
by propagation, without a path. A cycle never hangs either engine (evaluation runs in topological
order outside the cycles).

## 7. Functions

"Reference arguments" are arguments written as a cell or range reference; "value arguments" are
any other expression. Unless stated, a value argument that is itself a range is reduced as in §3.

| Function | Rules |
|---|---|
| `SUM(a, …)` | References: numbers only (text, booleans and blanks ignored; errors propagate). Value arguments: converted to numbers (`SUM("3", TRUE)` = 4; `SUM("x")` = `#VALUE!`). At least 1 argument |
| `AVERAGE(a, …)` | As SUM, divided by the count of numbers taken; none → `#DIV/0!` |
| `COUNT(a, …)` | References: count of numbers. Value arguments: counted when they convert to a number. Errors are never counted and never propagate |
| `COUNTA(a, …)` | References: count of non-blank cells (errors and empty text count). Value arguments: each counts 1 |
| `MIN(a, …)` / `MAX(a, …)` | As SUM; no numbers at all → 0 |
| `ABS(x)` | Absolute value |
| `ROUND(x, digits)` | `digits` truncated toward zero; negative digits round left of the point (`ROUND(1250,-2)` = 1300); §4 |
| `IF(test, then, [else])` | `test` → boolean; only the chosen branch is evaluated; no `else` → `FALSE` |
| `IFERROR(value, fallback)` | `fallback` (evaluated only then) when `value` is an error, else `value` |
| `AND(a, …)` / `OR(a, …)` | References: booleans and numbers (text and blanks ignored). Value arguments: converted to booleans. Nothing to test → `#VALUE!`. Errors propagate |
| `NOT(x)` | The opposite of `x` converted to a boolean |
| `SUMIF(range, criteria, [sum_range])` | Sums the `sum_range` (default `range`) cells at the positions where `range` matches `criteria`; `sum_range` must have the same size (else `#VALUE!`); only numbers are summed, an error at a matched position propagates. Criteria: a number or boolean = equality with that type; text = an optional operator `=`, `<>`, `<`, `>`, `<=`, `>=` (default `=`) and an operand read as a number when it is number-like, else as text (case-insensitive). `""` or `"="` match blank cells and empty text; `"<>"` matches non-blank cells; `<`/`>` only compare same-type cells. Error cells never match. No wildcards |
| `VLOOKUP(value, table, col, [approximate])` | `table` must be a reference (`#VALUE!` otherwise); `col` truncated: < 1 → `#VALUE!`, > the table's width → `#REF!`. `approximate` defaults to `TRUE`. Exact: the first row whose first cell equals `value` (§3 comparison, same type). Approximate: rows top to bottom, keeping the last row whose key (same type as `value`) is ≤ `value`, stopping at the first such key > `value`. Blank keys are skipped; a blank `value` or no match → `#N/A` |
| `XLOOKUP(value, lookup, return, [if_not_found], [match_mode], [search_mode])` | `lookup` and `return` are one row or one column of the same length (else `#VALUE!`). `match_mode` 0 exact (default), −1 exact or next smaller, 1 exact or next larger (other values `#VALUE!`; no wildcards). `search_mode` 1 first to last (default), −1 last to first (others `#VALUE!`). Ties: the first in search order. No match → `if_not_found` when given and not empty (evaluated only then), else `#N/A` |

Functions marked **server-only** in the registry (L-02: GL, GLBAL, TB, GLTAX, ASSETNBV) are never
evaluated by the browser: it shows the cell's cached server value `v` and the server recalculates on
save. Their signatures, arguments and errors: [Sheets ledger functions](sheets-ledger-functions.md).

## 8. Adding a function — checklist

1. Add its row to §7 (arguments, coercion, errors).
2. Add vectors (normal cases, coercion, errors, blanks) to `formula_vectors.json`.
3. Implement it in `frontend/src/sheets/engine/functions.ts` and
   `backend/numo9/sheets/formula/functions.py`; add it to the function catalogue the formula bar
   offers (`frontend/src/sheets/engine/catalogue.ts`).
4. Both vector suites green.

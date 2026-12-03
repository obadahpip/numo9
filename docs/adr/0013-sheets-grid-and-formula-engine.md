# ADR-0013: Sheets — an own virtualised DOM grid and an own formula engine written twice (TypeScript and Python) from one spec and one shared test-vector file; no HyperFormula

| | |
|---|---|
| **Status** | proposed — becomes accepted when the L-01 pull request is merged |
| **Date** | 2026-12-03 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | L-01-T01 (the phase plan calls it "ADR-005"; numbered 0013 here, like ADR-0004, 0006, 0008, 0010 and 0011 were renumbered). Implemented by L-01-T03 … T16; extended by L-02 (GL functions), L-03 (templates, versions, period lock) and L-04 (XLSX). |

## Context and problem statement

Component L (phase plan §6.6, project plan "Component L — Sheets") adds working papers inside each
organisation: a spreadsheet grid with formulas, formats, tabs, freeze panes, comments, autosave,
undo/redo and paste from Excel — 200 rows × 50 columns must scroll smoothly (≥ 55 fps) — and,
in L-02, functions that read the ledger (`=GL("1000","2026-01-01","2026-12-31","tax")`). The plan
fixes two rules that shape the choice: **the formula engine runs in the browser while editing and on
the server for the authoritative values, with the same results** (shared spec and shared tests),
and the engine must pass a **licence check** (risk register #8: "Sheets formula-engine licence or
parity issues"). Two things need a decision before any code: which **grid** draws the sheet and
which **formula engine** computes it — on both sides.

The repository is proprietary (`LICENSE`: "PROPRIETARY SOFTWARE … No licence is granted",
Agreement GMA-PFX-2026-003-A) and is delivered to the Client as a closed-source SaaS. The house
rules (agent brief, phase plan §4) are: no new third-party dependency unless unavoidable; licences
must allow closed-source distribution (the plan already rejected AG-Grid Enterprise "for licence");
screens are built from `@numo9/ui`, which already ships `@tanstack/react-virtual` (MIT) for the
DataGrid that scrolls 10,000 rows at 60 fps (A-10-T10).

## Decision drivers

1. **Licence** — usable in a proprietary, closed-source product without a paid licence or a
   copyleft obligation; no new dependency where the codebase can do it.
2. **Parity** — the browser and the server compute **identical** values for the same cells, proven
   by one test-vector file both test suites read (acceptance L-01-T04: ≥ 300 vectors).
3. **Extensible server-side functions** — L-02 adds GL, GLBAL, TB, GLTAX, ASSETNBV that only the
   server can evaluate (ledger access, permissions → `#NOACCESS`); the engine needs a function
   registry and a seam for "server-only" functions.
4. **Performance** — 200 × 50 scroll ≥ 55 fps; recalculation of a 10,000-cell sheet well under a
   frame budget for one edit; paste of 10,000 cells < 1 s.
5. **Accessibility** — screen readers must read the grid (ARIA grid roles, cell announcement; axe
   0 serious issues, L-01-T15).
6. **Excel familiarity** — accountants paste from Excel / Google Sheets and expect Excel's
   operators, precedence, error values and the common functions.

## Considered options

### Formula engine

1. **HyperFormula** (Handsontable) — a complete engine (≈ 400 functions, dependency graph,
   undo). **Licence: dual — GPLv3 or a paid proprietary licence key.** GPLv3 is a strong copyleft
   licence: using it in Numo9 would require releasing the client bundle's corresponding source under
   GPLv3, which the proprietary `LICENSE` and the Client agreement do not allow; the alternative is a
   per-developer commercial licence the Client would have to buy. It is also **TypeScript only** —
   the server would still need a second engine, so the parity problem is not solved.
2. **formula.js (MIT) + an own parser** — formula.js gives Excel function implementations in
   JavaScript but no parser, no references, no dependency graph and no cycle detection; its
   coercion rules are its own and it has **no Python counterpart**. The server would need a
   different library (Python options: `pycel` — GPLv3, rejected for the same reason; `formulas` —
   EUPL-1.2, copyleft; `xlcalculator` — MIT but built around reading XLSX files) whose semantics
   differ from formula.js in coercion, error propagation and rounding — exactly the parity risk the
   plan names.
3. **An own small engine, written twice from one spec** — a tokenizer, a Pratt parser to an AST,
   an evaluator with Excel's coercion rules, a function registry and a static dependency graph with
   cycle detection, implemented in TypeScript (client) and Python (server) from **one written
   specification** ([Sheets formula language](../architecture/sheets-formula-language.md)) and
   checked by **one JSON test-vector file** (`backend/tests/fixtures/sheets/formula_vectors.json`)
   read by both pytest and vitest — **chosen**.

### Grid

1. **Glide Data Grid** (MIT, canvas) — fast, but a canvas grid is invisible to screen readers
   unless an accessibility shadow DOM is maintained beside it; a new dependency (and its
   peer dependencies) for one screen.
2. **AG Grid / Handsontable** — AG Grid's spreadsheet features (range selection, clipboard) are
   in the Enterprise (commercial) edition; Handsontable is commercial for commercial use.
   Rejected for licence (and the plan's own §4 rejects AG-Grid).
3. **An own DOM grid virtualised with `@tanstack/react-virtual`** (already in `@numo9/ui`, MIT) —
   only the visible rows and columns are in the DOM, every cell is a real `role="gridcell"`
   element, styled with the design tokens; the A-10 DataGrid already proves this virtualiser at
   10,000 rows / 60 fps — **chosen**.

## Decision outcome

**Chosen:** formula engine option 3 and grid option 3 — **no new dependency** on either side.

### The formula engine — one spec, two implementations, one vector file

- **Spec**: [Sheets formula language](../architecture/sheets-formula-language.md) defines the
  grammar (Excel operators and precedence, `A1` / `$A$1` / ranges / `Tab!A1` / `'Tab name'!A1:B9`
  cross-tab references), value types (number, text, boolean, blank, error), coercion, comparison,
  number ↔ text conversion, error values (`#DIV/0!`, `#VALUE!`, `#REF!`, `#NAME?`, `#N/A`, `#NUM!`
  and Numo9's `#CIRC`), the 15-significant-digit result rule, `ROUND` half away from zero on the
  decimal digits, and every function (SUM, SUMIF, AVERAGE, COUNT, COUNTA, MIN, MAX, ABS, ROUND, IF,
  IFERROR, AND, OR, NOT, VLOOKUP, XLOOKUP).
- **Implementations**: `frontend/src/sheets/engine/` (TypeScript) and `backend/numo9/sheets/formula/`
  (Python), same module layout (tokens → parser → evaluator → functions → workbook recalculation).
- **Parity proof**: every vector `{sheets, formula | cells, expect}` runs in both test suites; a
  change to the spec adds vectors first. CI runs both suites, so a drift fails the build.
- **Numbers**: IEEE-754 doubles on both sides (JavaScript `number`, Python `float`), as in Excel and
  Google Sheets — `+ − × ÷` are bit-identical in both languages. A formula's final value, number
  comparisons and the text form use the **15-significant-digit** form (Excel's precision, so
  `=0.1+0.2` is `0.3` and `=0.1+0.2=0.3` is `TRUE`), which also absorbs the last-bit differences
  `^` can have between C `pow` and V8. `ROUND` rounds the decimal
  digits half away from zero (Excel: `=ROUND(2.675,2)` = 2.68), matching the house rule "half-up to
  the cent". Sheets are working papers: no amount is ever posted to the ledger from a sheet cell;
  L-02 reads ledger amounts as `Decimal` and hands them to the engine as numbers.
- **Circular references**: a static dependency graph (references in formulas) finds cycles before
  evaluation; every cell on a cycle shows `#CIRC` with the **cell path** (`A1 → B1 → A1`), cells
  that depend on a cycle get the `#CIRC` error value by propagation.
- **Server-only functions (seam for L-02)**: the registry marks a function `server`. The client
  never evaluates it — it shows the server's cached value of that cell (`v`) and the server
  recalculates on save; an unknown name is `#NAME?` on both sides.
- **Authority**: the client computes while you type; on save the server re-evaluates the workbook and
  stores each formula cell's value — what the API returns, L-03 snapshots and L-04 exports.

### The grid

- `@numo9/ui` `SheetGrid`: rows and columns virtualised with `@tanstack/react-virtual`, sticky
  headers, frozen rows / columns, selection ranges, in-cell editing, Excel's keyboard map (arrows,
  Enter, Tab, F2, Esc, Ctrl/⌘+C/V/X/Z/Y, Ctrl+arrow, Shift+arrow, Ctrl+Shift+arrow, Home/End,
  PageUp/Down, Delete). It knows nothing about formulas: it asks for each visible cell's display
  text, so `K-04`'s "L-01 component in constrained mode" and future grids can reuse it.
- ARIA: `role="grid"` with `aria-rowcount` / `aria-colcount`, rows and `gridcell`s carrying
  `aria-rowindex` / `aria-colindex`, `aria-selected`, `aria-activedescendant` focus and a polite
  live region that announces the active cell ("B3, 1,234.50, formula =SUM(B1:B2)").

### Consequences

- Good: no licence risk and no new dependency; the parity rule is enforced by tests, not by hope;
  the engine is small enough to read (and to extend for L-02's ledger functions); the grid is
  accessible by construction.
- Bad: we own the engine — fewer functions than Excel. Mitigation: the function list is the one the
  plan asks for plus the common neighbours; unknown functions are `#NAME?` (never a silent wrong
  value), L-04's import report lists cells using unsupported functions; adding a function means
  spec + vectors + two implementations (a checklist in the spec).
- Bad: doubles, not decimals, inside formulas. Mitigation: 15-digit normalisation, decimal `ROUND`,
  and the fact that sheets never post to the ledger.
- Bad: no array formulas / spills, no whole-column references (`A:A`), no 3-D references
  (`Sheet1:Sheet3!A1`) in L-01 — they are parse errors (`#NAME?`) and listed as such by L-04.

### Confirmation

- `backend/tests/test_sheets_formula_vectors.py` and `frontend/src/sheets/engine/vectors.test.ts`
  read the same file; both must pass all vectors (≥ 300) — CI runs both.
- `packages/ui/e2e/sheet-grid.spec.ts` measures 200 × 50 scrolling frame times (≥ 55 fps) the way
  A-10-T10 measured the DataGrid.
- `pnpm` lockfile unchanged by L-01 (no new package).

## Pros and cons of the options

### HyperFormula

- Good, because it is complete and fast, with a dependency graph and undo.
- Bad, because GPLv3 (copyleft) or a paid licence; TypeScript only — no server parity.

### formula.js + own parser (+ a Python library)

- Good, because MIT on the client and many functions.
- Bad, because two different engines (client vs server) with different semantics; the Python
  candidates are GPLv3 / EUPL or XLSX-oriented; a parser, references and cycle detection still
  have to be written.

### Own engine written twice

- Good, because one spec, one vector file, identical results; no licence or dependency; extensible
  for L-02.
- Bad, because the function set is ours to maintain (mitigated above).

### Glide Data Grid / AG Grid / Handsontable vs own DOM grid

- Glide: fast canvas but weak screen-reader support and a new dependency.
- AG Grid Enterprise / Handsontable: commercial licences.
- Own grid on TanStack Virtual: already a dependency, proven at 10k rows, real DOM cells for a11y;
  bad, because we maintain the keyboard map and selection model (covered by vitest and Playwright).

## More information

- Spec: [Sheets formula language](../architecture/sheets-formula-language.md).
- Revisit if the function list grows past what two implementations can carry (e.g. financial
  functions, array formulas): then evaluate a server-authoritative engine with a thin client.

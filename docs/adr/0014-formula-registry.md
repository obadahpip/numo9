# ADR-0014: Formula Registry — formulas as versioned data, a whitelisted Decimal expression language evaluated on Python's `ast`, approval by a second person, unit-labelled inputs

| | |
|---|---|
| **Status** | proposed — becomes accepted when the H-11 pull request is merged |
| **Date** | 2026-12-05 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | H-11-T01 (the phase plan calls it "ADR-006"; repository numbering is sequential and ADR-0006 is already the invoice-revisions decision, so it is ADR-0014). Implemented by H-11-T02 … T06; reused by FN-04 (`finance.cost_of_forgoing_discount`), H-12 (contribution-margin keys), H-13 (`kpi.inventory.*`) and FN-05. |

## Context and problem statement

Several Phase 2 deliverables compute figures with **the client's own equations**: the economic
order quantity and safety stock (H-11, Agreement 9.1(b)), the cost of forgoing a cash discount
(FN-04), contribution margin and price ratios (H-12), the management-accounting KPIs (H-13) and the
finance ratios of FN-05. The client supplies those equations — some late, some changing — and each
must be traceable: which equation, which version, who approved it, which inputs gave which
result. Hard-coding them would need a release per change and leave no record of the version a
figure was computed with. Storing them as text raises the opposite risk: evaluating user-supplied
text is code execution unless the language is closed.

The decision covers five points: the **expression language**, the **evaluator** (security,
arithmetic, limits), **versioning and resolution**, the **approval** workflow, and **units**.

## Decision drivers

- Exactness: money and quantities are `Decimal` everywhere in Numo9 (ADR-0003, ADR-0009); a
  formula must give the same digits as the client's worked example.
- Security: a formula is typed by a person in a browser; evaluating it must never reach Python
  objects, attributes, imports, files or unbounded CPU / memory.
- Traceability: every figure records the formula key and version it used; old figures can be
  re-explained after a newer version is approved.
- Segregation of duties: a formula changes figures for every organisation that uses it; one
  person must not be able to write and activate an equation alone.
- No new dependency (agent brief; licence rule of ADR-0013).
- Reuse: one registry and one small service API for every later deliverable.

## Considered options

1. **Hard-coded Python functions** per formula, the client's version shipped in a release.
2. **A third-party expression library** (`simpleeval`, `asteval`, `numexpr`, `py_expression_eval`).
3. **The Sheets formula engine** (ADR-0013, Excel syntax, TypeScript + Python twins).
4. **An own whitelisted evaluator on Python's `ast`** with `Decimal` arithmetic, formulas stored as
   versioned rows with an approval step.

## Decision outcome

**Chosen option: 4 — an own evaluator on `ast`, formulas as versioned, approved data.**

### 1. Expression language

A formula is a single arithmetic expression in Python syntax, e.g. `sqrt(2*D*S/H)`.

- **Numbers** — integer and decimal literals (`2`, `0.5`, `1e3`). No strings, booleans, `None`,
  lists, dicts or other literals.
- **Variables** — names of the formula's declared inputs (`D`, `sigma_d`, `L`). A name not
  declared in the inputs schema is rejected when the formula is saved.
- **Operators** — `+  -  *  /  **`, unary `-` and `+`, parentheses. No comparisons, boolean
  operators, conditional expressions, subscripts, attribute access, comprehensions or lambdas.
- **Functions** — `sqrt(x)`, `ln(x)`, `exp(x)`, `min(a, b, …)`, `max(a, b, …)`, `abs(x)`,
  `round(x[, places])` (half up), `ceil(x)`, `floor(x)`, `norm_ppf(p)` (the inverse of the standard
  normal distribution: the *z* of a service level, `norm_ppf(0.95)` = 1.6449). Positional arguments
  only; the callee must be a bare name in this list.

### 2. Evaluator (`numo9.formulas.evaluate(expression, inputs)`)

- Parsed with `ast.parse(expression, mode="eval")`; every node is checked against an **allow-list
  of node types** before anything is evaluated (a deny-list would miss new node types). Rejected
  with a stable code: `formulas.syntax`, `formulas.node` (forbidden construct — names it),
  `formulas.function` (unknown function), `formulas.name` (dunder or undeclared name).
- **`Decimal` arithmetic** in a local context: 34 significant digits, exponent range ±999,999,
  traps on invalid operations, division by zero and overflow; inputs are converted through
  `str()` (no binary float error); `norm_ppf` is the one float computation (Python's
  `statistics.NormalDist`, Acklam/Wichura accuracy ≈ 1e-15) rounded to 12 decimals.
- **Limits**: expression ≤ 1,000 characters, ≤ 200 AST nodes, depth ≤ 32, exponent of `**` at most
  1,000 in absolute value, ≤ 16 arguments per call, and a **wall-clock budget** (100 ms default)
  checked at every node — a pathological formula fails with `formulas.timeout`, never hangs a
  request.
- **Results** must be finite: NaN / infinity / domain errors (√ of a negative, ln 0) raise
  `formulas.domain`; division by zero `formulas.division_by_zero`. Callers decide what a refused
  value means (H-11 withholds the suggestion and logs it).
- The evaluator is pure (no database, no Django) and fuzzed with Hypothesis on random ASTs.

### 3. Versioning and resolution

- `Formula` rows: `key` (dotted, e.g. `inventory.eoq`), **scope** platform / practice /
  organisation (with the owner), `version` (1, 2, 3… per key and owner), `expression`, **inputs
  schema** (JSON list: `name`, `label`, `unit`, `min`, `max`, `sample`), `output_unit`, `status`
  draft → approved → retired, `effective_from`, `source_note`, `is_default`, author, approver.
- An **approved version is immutable** (expression, inputs, unit, dates); a change is a new
  version. At most **one approved version per key, owner and effective date** (database rule):
  approving a version with the same date retires the previous one; different dates co-exist and
  the newest date not after the calculation date applies (history stays explainable).
- **Resolution** for an organisation on a date: organisation version → serving practice versions
  (oldest assignment first) → platform version; only approved versions; drafts and retired
  versions are never used for figures.
- Every consumer stores the **formula key + version** next to the figure (H-11 suggestion rows,
  FN-04 bill banner, …) so the explainer can show formula, version, inputs and result.

### 4. Approval

- Saving a draft runs the **validation**: parse, allow-list, unknown-variable check against the
  inputs schema, and a **dry run** on the schema's sample inputs (the result must be finite).
- Approval needs the approve permission and an **approver different from the author**
  (`formulas.self_approval`). Platform defaults are seeded by data migrations, reviewed as code,
  approved by the system and labelled **"Numo9 default — replace with client formula"**.
- Created, changed, approved and retired versions are written to the audit log
  (`formulas.formula.*`) with the organisation or practice of the owner.

### 5. Units

Every input and the output carry a **unit label** (`units/year`, `CAD/order`, `CAD/unit/year`,
`days`, `%`). The registry does not do dimensional analysis — labels are shown in the editor, the
test console and every explainer so a reviewer sees what each symbol means; conversions (a
holding cost given as a % of unit cost, a lead time in days against a daily demand) happen in the
calling service before the formula is evaluated and are named in its explanation.

### Consequences

- Good: client equations load without a release, each figure is traceable to an approved version,
  the language is closed (no attribute access, no calls but the ten functions) and exact.
- Good: one service API (`resolve`, `evaluate_formula`, `register_default`) for FN-04, H-12, H-13
  and FN-05.
- Bad: no conditionals (`if`) in formulas — a client equation with a branch needs `min` / `max` /
  `abs` or two keys chosen by the calling service. Revisit if a client formula needs one.
- Bad: the registry has its own syntax (Python-like), different from Sheets' Excel syntax; the
  editor shows the allowed functions and the test console makes errors visible.

### Confirmation

Unit tests and a Hypothesis fuzz suite on the evaluator (malicious expressions such as
`__import__('os')`, attribute access, lambdas, comprehensions and huge powers are refused; random
well-formed ASTs either evaluate or raise a `FormulaError` — never another exception);
integration tests of validation and self-approval refusal; the database rule of one approved
version per key / owner / date.

## Pros and cons of the options

### Option 1 — hard-coded functions

- Good, because it is simple and fully typed.
- Bad, because every client change needs a release; versions and approval would be informal; the
  explainer could not show the client's own text.

### Option 2 — third-party library

- Good, because it is ready-made.
- Bad, because most work in `float`; `simpleeval` and `asteval` expose attribute access or a wide
  surface that must be locked down anyway; a new dependency for ~300 lines of code.

### Option 3 — the Sheets engine

- Good, because users know Excel syntax.
- Bad, because it is built for cell references and ranges, runs twice (browser + server) and has
  far more functions than a formula needs; coupling the registry to Sheets' release cycle.

### Option 4 — own `ast` evaluator (chosen)

- Good, because the allow-list is small and auditable, arithmetic is `Decimal`, no dependency.
- Bad, because it is code we maintain — mitigated by fuzzing and the closed function list.

## More information

- Code: `backend/numo9/formulas/` (`evaluator.py`, `models.py`, `services.py`, `validation.py`,
  `seeding.py`); guide: `docs/user-guide/eoq.md` (how to replace a formula).
- Revisit when a client formula needs a conditional or a lookup table.

# ADR-0016: Statutory payroll calculations as pure functions over input / output DTOs, with a calculation trace and one rounding policy

| | |
|---|---|
| **Status** | proposed — becomes accepted when the N-04 pull request is merged |
| **Date** | 2026-12-06 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR); the client's accountant reviews the formula ↔ code map (N-04-T27) |
| **Deliverable / task** | N-04-T01 (the phase plan calls it "ADR-006"; repository numbering is sequential and ADR-0006 is already the invoice-revision decision, so it is ADR-0016). Builds on [ADR-0015](0015-payroll-constants-as-versioned-data.md) (constants as versioned data). |

## Context and problem statement

N-04 computes CPP + CPP2, EI, QPP + QPP2, QPIP and federal and provincial income tax for every
pay-run line by CRA T4127 *Payroll Deductions Formulas*, Option 1 (and Revenu Québec TP-1015.F
for Quebec tax). The result must match the CRA Payroll Deductions Online Calculator (PDOC) to the
cent on 40 scenarios (N-04-T21), never exceed a year-to-date maximum across runs, be explainable
variable by variable to an accountant ("Explain this deduction", N-04-T24/T25) and be
reproducible years later from the edition a run used (ADR-0015). Several people build it at once
(the federal part, the provincial part T12–T16, the orchestrator T19, the API and UI), so the
interfaces between the parts must be fixed first.

## Decision drivers

1. **Correct to the cent, testable formula by formula** — every T4127 variable unit-tested
   against worked examples and fixtures without a database.
2. **Figures are data** — no rate, threshold or maximum in code (ADR-0015, phase plan §8 semgrep
   rule): every figure comes from `PayrollConstants` (N-01 `constants_for(pay_date, province)`).
3. **Explainable and auditable** — each deduction carries the variables, values, formula
   references and edition that produced it, stored with the line.
4. **Deterministic and reproducible** — same inputs + same edition → same result, byte for byte;
   no clock, no database, no randomness inside the formulas.
5. **Parallel work** — the provincial engine, the orchestrator, the API and the UI code against
   stable types before the federal part is finished.

## Considered options

1. **ORM-coupled calculators** — functions that read the run line, the worker, the TD1 rows and
   the earlier runs themselves while they compute.
2. **Pure functions over immutable input / output DTOs**, an assembly step that does all reading,
   and a trace object filled as the formulas run.
3. **Table lookup** — the CRA T4032 payroll deduction tables (amount ranges) instead of formulas.

## Decision outcome

**Chosen option:** "Pure functions over DTOs" (2), because it is the only option that meets all
five drivers: formulas run on plain values (1, 4), read figures only from the constants object
passed in (2), write every step to the trace (3), and the DTOs are the contract the parallel parts
share (5). Table lookup (3) is rejected: T4032 is published for a fixed set of pay periods and
rounds to income brackets — it can't match PDOC to the cent, and its tables are not the uploaded
edition data.

### The architecture

Package `numo9.payroll.statutory`:

| Module | Role | Reads the database? |
|---|---|---|
| `dto` | the input and output DTOs (frozen dataclasses, `Decimal` only) and `cents()` | no |
| `trace` | `Trace` / `TraceEntry` — the calculation trace, JSON round-trip | no |
| `inputs` | `assemble(run, line)` → `CalcInput` (bases, *P*, TD1, exemptions, YTD) | **yes** — the only reader with `ytd` |
| `ytd` | year-to-date accumulator per worker, employer and tax year | **yes** |
| `pension`, `ei` | CPP / CPP2 / QPP / QPP2, EI / QPIP (T05–T08) | no |
| `federal` | *A*, *T3*, *T1* and the federal tax per pay (T09–T11) | no |
| `provincial` | provincial / territorial tax *T2* and Quebec tax (T12–T16) — **seam** | no |
| `engine` | `calculate_line(inputs, constants)` → `CalcResult`; the pay-run calculator `apply_statutory(run, line)` registered in `numo9.payroll.runs.CALCULATORS` after the N-03 calculators | only `apply_statutory` |

The phase plan's `calculate_line(worker, period, items, ytd, constants)` is
`calculate_line(inputs, constants)`: worker, period, items (as bases) and YTD are fields of
`CalcInput`, so the formula layer never sees a model.

### The DTOs (stable from N-04-T04 — change only by adding optional fields)

**Input — `CalcInput`** (built by `inputs.assemble`; tests build it directly):

- identity: `worker_id`, `line_id`, `pay_date`, `tax_year` (= pay date's year), `province`,
  `quebec`;
- `periods` — T4127 *P* (the run's schedule, else the worker's pay schedule);
- `flags` — `RunFlags(run_type, off_cycle, bonus_method)` from `offcycle.calculation_flags`;
- `gross` — `GrossBases`: `taxable_federal` and `taxable_provincial` (*I*: taxable remuneration
  **before** the pre-tax deductions), `pensionable` (*PI*), `insurable` (*IE*),
  `qpip_insurable`, `gross_cash`, `taxable_benefits`, `bonus` (*B*, the non-periodic payment)
  and, for the bonus method (T17), `regular_taxable` / `regular_pre_tax` (federal and
  provincial) — the regular pay per period the payment is added to;
- `deductions` — `Deductions` per pay: `rpp_rrsp` (*F*), `alimony` (*F2*), `union_dues` (*U1*),
  their provincial counterparts (`rpp_rrsp_provincial`, `union_dues_provincial`), `lsvcc` (LSVCC
  shares withheld this pay — the LCF base), and annual: `prescribed_zone` (*HD*), `authorised`
  (*F1*), `other_credits` (*K3* amount), plus `extra: Mapping[str, Decimal]` for
  jurisdiction-specific inputs;
- `td1` — `TD1Input`: federal and provincial `ClaimInput(code, tc, total, defaulted, exempt)`,
  `additional_tax` (*L*), `prescribed_zone`;
- `exemptions` — `Exemptions`: `withhold_pension`, `withhold_ei`, `withhold_tax` (N-11
  `payroll_treatment`), `pension_exempt_reason` (`""`, `under_age`, `over_age`, `election`,
  `disability`), `pensionable_months` (*PM*, 0–12), `ei_exempt`;
- `ytd` — `YTD` before this line: `pensionable`, `insurable`, `qpip_insurable`, `cpp`, `cpp2`,
  `qpp`, `qpp2`, `ei`, `qpip`, employer amounts, `taxable_federal`, `taxable_provincial`,
  `federal_tax`, `provincial_tax`, `non_periodic` / `f5b` (*B1* and *F5B* year to date, T17), and
  `employer` / `payroll_account` (who the maxima are per);
- `ei_employer_multiplier` — `None` = the edition's (1.4), else the reduced rate.

**Output — `CalcResult`**: `contributions` (`Contributions`: plan `CPP`/`QPP`, `pension`,
`pension2`, `ei`, `qpip` and the employer `pension_employer`, `pension2_employer`,
`ei_employer`, `qpip_employer`, `maxima_reached`), `federal` (`FederalTax`: `a`, `ni`, `r`, `k`,
`tc`, `k1`–`k4`, `f5a`, `t3`, `lcf`, `abatement`, `t1`, `per_period`, `additional`),
`provincial` (`ProvincialTax`: `jurisdiction`, `code` = `provincial_tax` or `quebec_tax`, `t2`,
`per_period`, `details`), `warnings`, `trace`, the edition, and `items()` — the
`(kind, code, amount)` rows the calculator writes (`cpp`, `cpp2`, `qpp`, `qpp2`, `ei`, `qpip`,
`federal_tax`, `provincial_tax` / `quebec_tax`, and `…_employer`), codes the GL mapping
(`glmap.STATUTORY_CODES` / `EMPLOYER_CODES`) already knows.

**The provincial seam** — `numo9.payroll.statutory.provincial.provincial_tax(inputs, constants,
contributions, federal, trace) -> ProvincialTax`. N-04-T04 ships it returning no tax with the
warning `payroll.calc.provincial_pending`; the provincial work (T12–T16) replaces the body of that
module only. It reads *A* from `federal.a` (and its own *KP*, *K1P* … from the constants'
provincial rows) and writes its variables to the same trace under step `provincial`.

### The trace

`Trace(edition_id, edition_name)` collects `TraceEntry(step, variable, value, formula, edition,
working, note)` in calculation order: `step` groups the entries (`inputs`, `cpp`, `cpp2`, `qpp`,
`ei`, `qpip`, `federal`, `provincial`), `variable` is the T4127 name (`C`, `PI`, `A`, `K2`,
`T1` …; the UI translates it, T27), `value` a `Decimal` (or text / integer / boolean), `formula`
the reference (`T4127 Option 1 — C (CPP contribution)`), `edition` the edition name, `working`
the substituted expression (`0.0595 × (2,615.38 − 134.62)`). `Trace.to_json()` is plain JSON
(decimals as strings, never floats); `Trace.from_json()` rebuilds it exactly. The calculator stores
`CalcResult.as_dict()` (results + trace) on the line (`PayRunLine.trace`) for the Explain API.

### Rounding policy

- Money is `Decimal`; rounding is **ROUND_HALF_UP to the cent** (`dto.cents`), never banker's
  rounding, never float.
- A **contribution or premium** (CPP, CPP2, QPP, QPP2, EI, QPIP, employer EI) is rounded once, at
  its per-pay amount — that is the amount deducted and the amount later formulas use (*K2* uses
  P × C with the rounded C).
- **Income tax intermediates** (*A*, *K*, *K1* … *T3*, *T1*) keep full precision; only the
  per-pay tax (*T1 ÷ P*, *T2 ÷ P*) is rounded, federal and provincial separately (the stub and the
  remittance show them separately), then *L* is added.
- The CPP / QPP **basic exemption per pay** (exemption ÷ *P*) drops the third decimal (T4127
  rounding rule, Table 6.1: 3,500 ÷ 26 = 134.61) and stays the same all year.
- Annual figures derived from the edition (a maximum pro-rated by *PM* ÷ 12, the base-CPP maximum
  for *K2*) are rounded to the cent when derived.
- A negative contribution, *A*, *T3*, *T1* or tax per pay becomes 0 (T4127); a YTD maximum caps
  the contribution at `max − YTD`, never below 0.
- `rounding.finalize` (N-04-T18) is the last step of every calculation: each per-pay amount a
  line receives (contributions, tax per pay, *L*, Quebec additional tax, tax on a bonus) is
  rounded half up to the cent and floored at 0; an amount it had to change is noted in the trace
  (`payroll.calc.rounded` / `payroll.calc.negative_floored`) — property tests check it never does.

### Non-periodic payments (bonus method, N-04-T17)

A line of a run flagged for the bonus method (`offcycle.calculation_flags` — bonus and
termination runs by default) is computed by `statutory.bonus`: the tax on the payment *B* is the
annual tax on *A* with the payment minus the annual tax on *A* without it (federal and
provincial separately, each floored at 0 and rounded to the cent), *A* being the worker's regular
pay annualised plus the earlier non-periodic payments of the year (*B1*); *F3* and *F5B* reduce
the payment. CPP / QPP on a payment paid on its own has no basic exemption. The regular pay comes
from the worker's latest regular line of the year, else the pay record (flagged).

### Year-to-date

YTD is per worker, per **employer** (the organisation — its BN; its RP payroll account in force
on the pay date is recorded) and per **tax year** (the pay date's year): the sum of the worker's
lines on **posted or paid** runs with an earlier pay date (same pay date: an earlier run), plus —
so a maximum is never exceeded by two runs prepared at once — the worker's lines on runs already
**calculated, submitted or approved** before this one; voided runs and their reversal runs stay
out (they net to zero). Amounts come from the stored bases (`PayRunLine.bases`) and the items by
code. Provincial moves within the year keep one YTD per employer; each line is calculated with the
province on its pay date (`jurisdiction.refresh_provinces`), and after a move into or out of
Quebec the other plan's contributions count toward the new plan's maximum, converted by the rates
(`pension.other_plan_ytd`: DQ × CPP rate ÷ QPP rate, T4127; the reverse mirrors it) — N-04-T20.

### Consequences

- Good: every formula is a unit test away from a T4127 worked example; PDOC fixtures (T21) feed
  `CalcInput` JSON straight in.
- Good: the provincial engine, the orchestrator, the Explain API and the UI work against fixed
  types from the T04 commit on.
- Good: the stored trace answers "why is CPP 143.27?" without recomputing — and a posted run keeps
  the trace of the edition it used.
- Bad: assembly duplicates some reading other modules do (bases, TD1). Mitigation: assembly calls
  those modules' public functions (`benefits.bases_for`, `td1.claim_for`,
  `classification.payroll_treatment`), never their tables.
- Bad: `CalcInput` is wide. Mitigation: grouped sub-DTOs with zero defaults; tests build only what
  they need.
- Bad: inputs the people records don't capture yet (CPT30 election, CPP disability, EI-exempt
  owner, prescribed-zone amount, F1 / K3 authorisations, reduced EI rate) default to "none" behind
  named seams in `inputs` until a record exists.

### Confirmation

- Tests: `tests/test_payroll_calc_*.py` — DTOs and trace round-trip, assembly from a run line,
  YTD (unit + Hypothesis property "YTD = sum of posted lines"), one file per formula with T4127
  worked examples and fixtures, including maxima reached mid-run.
- Review: no numeric literal of a statutory figure in `numo9/payroll/statutory/` (phase plan §8);
  the formula ↔ code map (T27).

## Pros and cons of the options

### ORM-coupled calculators

- Good, because there is no assembly layer.
- Bad, because every formula test needs a database, a run and an edition; results depend on what
  the database holds at call time (drivers 1, 4); the provincial agent can't start before the
  models settle (5).

### Pure functions over DTOs

- Good, because of drivers 1–5.
- Bad, because of the assembly duplication and the wide input type (consequences above).

### Table lookup (T4032)

- Good, because it is what small payroll tools did historically.
- Bad, because it is approximate by design (driver 1), its tables are not the uploaded edition
  (driver 2), and it explains nothing (driver 3).

## More information

- CRA T4127 *Payroll Deductions Formulas* (122nd edition, January 2026, and the July 2026
  edition), Option 1; Revenu Québec TP-1015.F.
- Phase 3 plan, card N-04; [ADR-0015](0015-payroll-constants-as-versioned-data.md);
  [Payroll edition template](../payroll/edition-template.md).

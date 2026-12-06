# Pay item treatment table (N-03)

How each **system pay item type** is calculated, taxed and reported. The seeds live in
`backend/numo9/payroll/item_seed.py`; every organisation gets them the first time it is entitled to
Payroll (and lazily on first use). The treatment of a system type is locked — an organisation that
needs a different treatment creates a type of its own, and the validation rules below apply to it.

!!! warning "Review by the client's accountant"
    The treatment follows the CRA *Employers' Guide — Taxable Benefits and Allowances* (T4130), the
    T4 guide (RC4120) and the Revenu Québec RL-1 guide **as GMA knows them**. The phase plan's risk
    register asks the client's accountant to review this table before production use (N-03 risks).
    Statutory figures (CPP, EI, QPP, QPIP rates and maxima, income-tax tables, automobile rates)
    are **data** from the payroll edition in force, never code.

## Legend

- **Tax** — added to federal and provincial (outside Québec) taxable income; **QC** — added to
  Québec taxable income. For a **pre-tax deduction** the same marks say which income-tax bases it
  *reduces*.
- **CPP/QPP** — pensionable earnings; **EI** — insurable earnings; **QPIP** — QPIP-insurable
  (Québec employees only); **Vac** — counts toward vacation pay.
- **Kind** — how it appears on the pay run: earning (gross pay, posted to gross wages), deduction,
  benefit (non-cash — not posted, income for tax), reimbursement (paid with net pay, not gross),
  employer (employer cost and its liability).

## System types

| Code | Name | Category / kind | Calculation | Tax | QC | CPP/QPP | EI | QPIP | Vac | T4 | RL-1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `salary` | Regular salary | Earning | From Job & pay (annual ÷ periods) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 | A |
| `hourly` | Regular hours | Earning | From Job & pay (hours × rate) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 | A |
| `overtime` | Overtime 1.5× | Earning | Hours × rate × 1.5 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 | A |
| `double_time` | Double time 2× | Earning | Hours × rate × 2 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 | A |
| `vacation_pay` | Vacation pay | Earning | % of vacationable earnings | ✓ | ✓ | ✓ | ✓ | ✓ | — | 14 | A |
| `stat_holiday_pay` | Statutory holiday pay | Earning | Amount (N-13 rules) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 | A |
| `commission` | Commission | Earning | Amount | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 + code 42 | A + M |
| `bonus` | Bonus | Earning | Amount | ✓ | ✓ | ✓ | ✓ | ✓ | — | 14 | A |
| `retro_pay` | Retroactive pay | Earning | Amount | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 14 | A |
| `rrsp` | RRSP (through payroll) | Pre-tax deduction | Amount | reduces | reduces | — | — | — | — | not reported (carrier's receipt) | — |
| `union_dues` | Union dues | Pre-tax deduction | Amount | reduces | reduces | — | — | — | — | 44 | F |
| `charitable_donations` | Charitable donations | Post-tax deduction | Amount | — | — | — | — | — | — | 46 | N |
| `group_term_life` | Group term life insurance | Taxable benefit, non-cash | Premiums + sales tax − employee share | ✓ | ✓ | ✓ | **no** | ✓ | — | 14 + code 40 | A + L |
| `automobile` | Automobile standby & operating | Taxable benefit, non-cash | Automobile calculator (CRA method) | ✓ | ✓ | ✓ | **no** | ✓ | — | 14 + code 34 | A + W |
| `housing` | Board and lodging | Taxable benefit, non-cash | Fair market value − rent paid | ✓ | ✓ | ✓ | only with cash pay in the period | ✓ | — | 14 + code 30 | A + V |
| `allowance` | Taxable allowance | Taxable benefit, **cash** (earning) | Amount, or km × the organisation's rate | ✓ | ✓ | ✓ | ✓ | ✓ | — | 14 + code 40 | A + L |
| `qc_private_health` | Private health plan (Québec) | Taxable benefit, non-cash | Amount | — | ✓ | ✓ (QPP) | no | ✓ | — | not on the T4 | A + J |
| `expense_reimbursement` | Expense reimbursement | Reimbursement | Amount | — | — | — | — | — | — | not reported | — |
| `eht` | Employer health tax | Employer contribution | Rate over the annual exemption (data) | — | — | — | — | — | — | not reported | — |
| `workers_comp` | Workers' compensation (WSIB / WCB) | Employer contribution | Rate × earnings to the yearly maximum (data) | — | — | — | — | — | — | not reported | — |
| `rrsp_match` | RRSP match (employer) | Employer contribution, taxable | % of the RRSP deduction, capped (data) | ✓ | ✓ | ✓ | ✓ | ✓ | — | 14 + code 40 | A + L |

"Code 40" and the other **other-information codes** are reported in addition to box 14, which
already includes the amount; the RL-1 boxes J, L, M, V and W are likewise included in box A.

## Rules every type follows (validation, N-03-T05)

| Rule | Refusal code |
|---|---|
| A reimbursement is never taxable, pensionable, insurable, vacationable or non-cash, and never on a slip | `payroll.item_type.reimbursement_taxed`, `.reimbursement_reported` |
| Only a taxable benefit can be non-cash; a non-cash benefit is not EI-insurable (board and lodging: "insurable when cash pay is paid") | `.non_cash_category`, `.non_cash_insurable`, `.cash_pay_rule` |
| Deductions are never pensionable, insurable or vacationable; a pre-tax deduction reduces at least one income-tax base, a post-tax one none | `.deduction_flags`, `.pre_tax_reduces`, `.post_tax_flags` |
| Employer contributions don't earn vacation pay | `.employer_vacationable` |
| Taxable federally or provincially ⇒ a T4 box or code; taxable in Québec ⇒ an RL-1 box; a taxable benefit needs its other-information code | `.unreported`, `.benefit_code` |
| Otherwise a box **or** an explicit "not reported"; boxes and codes exist in the reference table | `.reporting`, `.unknown_box` |
| Formula handlers belong to their categories; system types keep treatment, calculation and boxes | `.formula_category`, `.system_locked` |

## How the bases are built (N-03-T08)

For each pay-run line, `numo9.payroll.benefits.bases_for(line)` adds every item to the bases its
treatment marks and stores them on the line (`PayRunLine.bases`) for the statutory engine (N-04)
and the slips (N-08):

- taxable federal / provincial income = cash earnings + taxable benefits − pre-tax deductions
  (for a Québec employee the provincial base is Québec taxable income);
- pensionable = cash earnings + taxable benefits marked pensionable;
- EI insurable = cash earnings only (plus board and lodging when cash pay is paid);
- QPIP insurable (Québec) = cash earnings + benefits marked QPIP-insurable;
- a benefit taxable only in Québec adds nothing outside Québec (warning);
- taxable benefits with no cash pay in the period raise an amber warning (negative net pay risk).

## Automobile benefit (N-03-T09)

Standby charge + operating expense benefit − the employee's reimbursements, with the edition's
`auto_*` figures ([edition template](edition-template.md)): 2 % of the cost per 30-day period (1.5 %
for car salespeople) or 2/3 of the lease cost; reduced when business use is over 50 % and personal
kilometres are at most 1,667 per 30-day period; operating benefit 0.34 per personal km in 2026
(0.31 for car salespeople) or, on the employee's written election, 50 % of the standby charge.
Example: a 36,000.00 car available all year (12 periods), 10,000 of 30,000 km personal → standby
8,640.00 reduced to 4,319.14, operating 3,400.00, total 7,719.14 = 296.89 per bi-weekly pay.

## Employer contributions (N-03-T11)

Rates and thresholds are rows of `EmployerContributionRate` per organisation, province and dates.
Seeded: Ontario EHT 1.95 % above the 1,000,000.00 exemption of an eligible employer (unconfirmed —
a non-eligible employer sets the exemption to 0). Workers' compensation rates are the
organisation's own (e.g. 0.013 = 1.30 per 100.00, with the yearly maximum assessable earnings).
EHT is counted in pay order across the year's runs, so the exemption is honoured to the cent.
The Québec **Health Services Fund** is configured the same way when the organisation needs it: an
employer contribution type of code `hsf` (formula `eht`) with its QC rate — it is remitted to
Revenu Québec (N-07-T06).

## T4 boxes per type — fixture (N-03-T15)

`backend/tests/test_payroll_benefit_t4_fixtures.py` pays one employee per type 10,000.00 salary +
1,000.00 of the type, posts the pay and builds the T4 with the year-end aggregator: group term
life → 14 + code 40 (box 24 unchanged, 26 +1,000.00); automobile → 14 + code 34 (same); board and
lodging → 14 + code 30 (24 and 26 +1,000.00: cash pay in the same pay); taxable allowance and RRSP
match → 14 + code 40 (24 and 26 +1,000.00); commission → 14 + code 42; union dues → box 44;
charitable donations → box 46; RRSP, expense reimbursement, workers' compensation → nothing;
Québec private health plan → not on the T4 (RL-1 box J), 26 and 56 +1,000.00.

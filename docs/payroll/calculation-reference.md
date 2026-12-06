# Payroll calculation reference — formula ↔ code

Phase 3, deliverable N-04 (task N-04-T27). This page maps every variable of the statutory
calculation — the T4127 Option 1 letters (CRA *Payroll Deductions Formulas*) and, for Quebec
provincial tax, Revenu Québec's TP-1015.F letters — to the code that works it out, and to the
label "Explain this deduction" shows for it (en-CA / fr-CA message ids `payroll.trace.*`,
`frontend/src/payroll/runs/traceLabels.ts`). Rates, maxima, brackets and credits are **data**:
they come from the payroll edition in force on the pay date (N-12 / N-01), never from code.

## How a line is calculated

1. `numo9.payroll.statutory.orchestrator.calculate_run` runs the registered calculators on every line
   (`runs.CALCULATORS`; the statutory engine `engine.apply_statutory` is last) in a job for large runs,
   and stores the constants snapshot ("computed with").
2. `inputs.assemble` builds the `CalcInput` (bases, *P*, TD1 claims, exemptions, YTD — `ytd.py`).
3. `engine.calculate_line` runs the steps below in order; each formula writes its variables to the
   `Trace` (`trace.py`: step, variable, value, formula reference, edition, working, note).
4. `rounding.finalize` rounds every per-pay amount to the cent half up and floors negatives (step
   `inputs`, entries such as `federal.per_period`; label `payroll.trace.rounded`).
5. The result (`CalcResult.as_dict()`) is stored in `PayRunLine.trace`; `GET …/lines/<line>/explain`
   (`explain_api.py`) returns it and `review.maxima` / `review.line_statutory` summarise it for the
   review step. Nothing is recalculated when it is explained.

Notes left by a step (`payroll.calc.*_max_reached`, `pension_exempt.*`, `ei_exempt`, `rounded`,
`negative_floored` …) are shown in words by the drawer (`payroll.explain.note*`).

See also [ADR-0016](../adr/0016-statutory-calculation-architecture.md).

## CPP / QPP base contribution (steps `cpp`, `qpp`)

Code: `numo9/payroll/statutory/pension.py` — `base_contribution`, `other_plan_ytd`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `PI` | Pensionable earnings of the pay | — | `payroll.trace.pi` |
| `PM` | Months pensionable in the year | months in the pensionable window (`inputs.pension_status`) | `payroll.trace.pm` |
| `D` | Contributions year to date (this employer) | — | `payroll.trace.d` |
| `D_other` | Other plan's contributions this year, converted (province change) | DQ × CPP rate ÷ QPP rate (or the reverse) | `payroll.trace.dOther` |
| `D_total` | Contributions counted toward the maximum | D + D_other | `payroll.trace.dTotal` |
| `max` | Maximum contribution for the year (pro-rated by months) | maximum × PM ÷ 12 | `payroll.trace.max` |
| `exemption` | Basic exemption for the pay | basic exemption ÷ P (third decimal dropped) | `payroll.trace.exemption` |
| `room` | Room left under the maximum | max − D (≥ 0) | `payroll.trace.room` |
| `rate_x_earnings` | Rate × earnings of the pay | rate × (PI − exemption) (≥ 0) | `payroll.trace.rateXEarnings` |
| `C` | CPP contribution of the pay | lesser of room and rate × earnings | `payroll.trace.c` |
| `QC` | QPP contribution of the pay | lesser of room and rate × earnings (QPP) | `payroll.trace.qc` |
| `C_employer` | Employer contribution (same amount) | = C | `payroll.trace.cEmployer` |
| `QC_employer` | Employer contribution (same amount) | = QC | `payroll.trace.qcEmployer` |

## CPP2 / QPP2 second additional contribution (steps `cpp2`, `qpp2`)

Code: `numo9/payroll/statutory/pension.py` — `second_contribution`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `PIYTD` | Pensionable earnings year to date | — | `payroll.trace.piytd` |
| `W` | Earnings already assessed for the base plan (YMPE threshold) | greater of PIYTD and YMPE × PM ÷ 12 | `payroll.trace.w` |
| `D2` | Second additional contributions year to date | — | `payroll.trace.d2` |
| `D2_other` | Other plan's second contributions this year, converted | converted like D_other | `payroll.trace.d2Other` |
| `D2_total` | Second contributions counted toward the maximum | D2 + D2_other | `payroll.trace.d2Total` |
| `max` | Maximum contribution for the year (pro-rated by months) | second maximum × PM ÷ 12 | `payroll.trace.max` |
| `room` | Room left under the maximum | max − D2 | `payroll.trace.room` |
| `rate_x_earnings` | Rate × earnings of the pay | (PIYTD + PI − W) × second rate | `payroll.trace.rateXEarnings` |
| `C2` | Second additional contribution of the pay | lesser of room and rate × earnings above W | `payroll.trace.c2` |
| `C2_employer` | Employer second contribution (same amount) | = C2 | `payroll.trace.c2Employer` |

## EI premium (step `ei`)

Code: `numo9/payroll/statutory/ei.py` — `ei_premium`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `IE` | Insurable earnings of the pay | — | `payroll.trace.ie` |
| `D1` | EI premiums year to date (this employer) | — | `payroll.trace.d1` |
| `MIE` | Maximum insurable earnings for the year | — | `payroll.trace.mie` |
| `room` | Room left under the maximum | maximum premium − D1 | `payroll.trace.room` |
| `rate_x_earnings` | Rate × earnings of the pay | rate × IE | `payroll.trace.rateXEarnings` |
| `EI` | EI premium of the pay | lesser of room and rate × IE | `payroll.trace.ei` |
| `EI_employer` | Employer EI premium (multiplier × EI) | multiplier (1.4 or reduced rate) × EI | `payroll.trace.eiEmployer` |

## QPIP premium (step `qpip`, Quebec employment)

Code: `numo9/payroll/statutory/ei.py` — `qpip_premium`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `QIE` | QPIP-insurable earnings of the pay | — | `payroll.trace.qie` |
| `room` | Room left under the maximum | maximum − QPIP YTD | `payroll.trace.room` |
| `rate_x_earnings` | Rate × earnings of the pay | employee rate × QIE | `payroll.trace.rateXEarnings` |
| `PPIP` | QPIP premium of the pay | lesser of room and rate × QIE | `payroll.trace.ppip` |
| `PPIP_employer` | Employer QPIP premium | lesser of employer room and employer rate × QIE | `payroll.trace.ppipEmployer` |

## Federal income tax (step `federal`)

Code: `numo9/payroll/statutory/federal.py` — `annual_income` (A), `basic_tax` (K1 … T3), `labour_credit`, `federal_tax` (T1, per pay).

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `P` | Pay periods in the year | — | `payroll.trace.p` |
| `I` | Gross taxable pay of the period | — | `payroll.trace.i` |
| `F` | RPP / RRSP contributions deducted at source | — | `payroll.trace.f` |
| `F2` | Support payments deducted | — | `payroll.trace.f2` |
| `U1` | Union dues | — | `payroll.trace.u1` |
| `F5` | CPP / QPP enhancement deduction of the pay | C × (rate − base rate) ÷ rate + C2 | `payroll.trace.f5` |
| `F5A` | Enhancement deduction on regular pay | F5 × (PI − B) ÷ PI | `payroll.trace.f5a` |
| `HD` | Northern residents deduction (annual) | — | `payroll.trace.hd` |
| `F1` | Annual deductions authorised (TD1 / CRA letter) | — | `payroll.trace.f1` |
| `B_annual` | Non-periodic payments added to annual income (bonus method) | B1 + B − F3 − F5B (bonus method) | `payroll.trace.bAnnual` |
| `A` | Annual taxable income | P × (I − F − F2 − F5A − U1) − HD − F1 | `payroll.trace.a` |
| `lowest_rate` | Lowest tax rate (rate of the credits) | rate of the first bracket | `payroll.trace.lowestRate` |
| `R` | Federal tax rate for A's bracket | bracket of A | `payroll.trace.r` |
| `K` | Federal constant for A's bracket | bracket of A | `payroll.trace.k` |
| `NI` | Net income for the basic personal amount | A + HD | `payroll.trace.ni` |
| `TC` | Federal personal claim amount (TD1) | TD1 claim (BPAF phased by NI) | `payroll.trace.tc` |
| `K1` | Personal tax credits | lowest rate × TC | `payroll.trace.k1` |
| `K2_pension_max` | Base pension contributions eligible for the credit (cap) | base maximum × PM ÷ 12 | `payroll.trace.k2PensionMax` |
| `K2` | CPP and EI tax credits | lowest rate × [min(P × C × base share, cap) + min(P × EI, EI max)] | `payroll.trace.k2` |
| `K2Q` | QPP, EI and QPIP tax credits | as K2 + min(P × PPIP, QPIP max) (Quebec) | `payroll.trace.k2q` |
| `K3` | Other authorised tax credits | lowest rate × other credits | `payroll.trace.k3` |
| `K4` | Canada employment credit | lesser of lowest rate × A and lowest rate × CEA | `payroll.trace.k4` |
| `T3` | Basic federal tax (annual) | R × A − K − K1 − K2 − K3 − K4 (≥ 0) | `payroll.trace.t3` |
| `LCF` | Labour-sponsored funds credit | labour-sponsored funds credit | `payroll.trace.lcf` |
| `abatement` | Quebec abatement (16.5 % of basic federal tax) | 16.5 % × T3 (Quebec) | `payroll.trace.abatement` |
| `T1` | Annual federal tax payable | T3 − LCF (− abatement) | `payroll.trace.t1` |
| `T1_per_period` | Federal tax of the period (T1 ÷ P, to the cent) | T1 ÷ P, to the cent | `payroll.trace.t1PerPeriod` |
| `L` | Additional tax requested per pay (TD1) | TD1 additional tax | `payroll.trace.l` |
| `T` | Federal tax | 0 when not withheld | `payroll.trace.t` |
| `federal_tax` | Federal tax deducted this pay | T1 ÷ P + L | `payroll.trace.federalTax` |

## Provincial / territorial income tax (step `provincial`)

Code: `numo9/payroll/statutory/provincial/generic.py` — `basic_tax`, `k2p`, `k4p`, `calculate`; `numo9/payroll/statutory/provincial/specifics.py` — `claim_amount`, `supplemental_credit`, `surtax`, `health_premium`, `ontario_reduction`, `income_tested_reduction`, `low_income_reduction`, `labour_credit`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `A` | Annual taxable income | = federal A | `payroll.trace.a` |
| `NI` | Net income for the basic personal amount | net income for the BPA | `payroll.trace.ni` |
| `BPAP` | Provincial basic personal amount | provincial BPA (phased where the edition says so) | `payroll.trace.bpap` |
| `TCP` | Provincial claim amount (TD1) | TD1 provincial claim | `payroll.trace.tcp` |
| `V` | Provincial tax rate for A's bracket | bracket of A | `payroll.trace.v` |
| `KP` | Provincial constant for A's bracket | bracket of A | `payroll.trace.kp` |
| `K1P` | Provincial personal tax credits | lowest rate × TCP | `payroll.trace.k1p` |
| `K2P` | Provincial CPP / QPP and EI credits | lowest rate × (base CPP + EI, capped) | `payroll.trace.k2p` |
| `K3P` | Other provincial credits authorised | — | `payroll.trace.k3p` |
| `K4P` | Provincial / territorial employment credit | lowest rate × lesser of A and the employment amount | `payroll.trace.k4p` |
| `K5P` | Provincial supplemental credit | supplemental credit (data) | `payroll.trace.k5p` |
| `T4` | Basic provincial tax | V × A − KP − K1P − K2P − K3P − K4P − K5P (≥ 0) | `payroll.trace.t4` |
| `V1` | Provincial surtax | surtax on T4 (ON, PE …) | `payroll.trace.v1` |
| `V2` | Ontario Health Premium | Ontario Health Premium (by A) | `payroll.trace.v2` |
| `S` | Provincial tax reduction | ON / BC / other reductions | `payroll.trace.s` |
| `Y` | Tax reduction for dependants | reduction for dependants | `payroll.trace.y` |
| `LCP` | Provincial labour-sponsored funds credit | — | `payroll.trace.lcp` |
| `T2` | Annual provincial tax payable | T4 + V1 + V2 − S − LCP (≥ 0) | `payroll.trace.t2` |
| `T2/P` | Provincial tax of the period (T2 ÷ P, to the cent) | T2 ÷ P, to the cent | `payroll.trace.t2PerPeriod` |
| `L` | Additional tax requested per pay (TD1) | additional provincial tax | `payroll.trace.l` |

## Quebec income tax — Revenu Québec TP-1015.F (step `provincial`, province QC)

Code: `numo9/payroll/statutory/provincial/quebec.py` — `calculate`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `G` | Remuneration of the period | — | `payroll.trace.qcG` |
| `F` | Deductions of the period (RPP, union dues …) | — | `payroll.trace.qcF` |
| `H` | Deduction for workers | deduction for workers | `payroll.trace.qcH` |
| `CSA` | Deduction for additional QPP contributions | additional QPP contributions deduction | `payroll.trace.qcCsa` |
| `J` | Annual deductions (TP-1015.3) | — | `payroll.trace.qcJ` |
| `J1` | Annual deductions authorised by Revenu Québec | — | `payroll.trace.qcJ1` |
| `B_annual` | Non-periodic payments added to I (bonus method) | bonus method | `payroll.trace.qcBAnnual` |
| `I` | Annual taxable income (Quebec) | P × (G − F − H − CSA) − J − J1 (+ B) | `payroll.trace.qcI` |
| `T` | Quebec tax rate for I's bracket | bracket of I | `payroll.trace.qcT` |
| `K` | Quebec constant for I's bracket | bracket of I | `payroll.trace.qcK` |
| `E` | Personal tax credit amounts (TP-1015.3) | TP-1015.3 claim amounts | `payroll.trace.qcE` |
| `K1` | Other credits authorised by Revenu Québec | — | `payroll.trace.qcK1` |
| `Y` | Annual Quebec tax | T × I − K − E × lowest rate − K1 (≥ 0) | `payroll.trace.qcY` |
| `Y/P` | Quebec tax of the period (Y ÷ P, to the cent) | Y ÷ P, to the cent | `payroll.trace.qcYPerPeriod` |
| `L` | Additional tax per pay (TP-1015.3) | TP-1015.3 additional tax | `payroll.trace.qcL` |

## Bonus method — non-periodic payments (step `bonus`, off-cycle runs)

Code: `numo9/payroll/statutory/bonus.py` — `calculate`.

| Variable | Meaning | Formula | Label id |
|---|---|---|---|
| `B` | Non-periodic payment of this pay | — | `payroll.trace.b` |
| `I` | Gross taxable pay of the period | regular pay per period | `payroll.trace.i` |
| `B1` | Non-periodic payments earlier this year | — | `payroll.trace.b1` |
| `F3` | RPP / RRSP deducted from the payment | — | `payroll.trace.f3` |
| `F5B` | Enhancement deduction on the payment | enhancement share of the payment | `payroll.trace.f5b` |
| `F5BYTD` | Enhancement deductions on payments year to date | — | `payroll.trace.f5bytd` |
| `A_without` | Annual taxable income without the payment | annual A with regular pay only | `payroll.trace.aWithout` |
| `A_with` | Annual taxable income with the payment | annual A including B1 + B − F3 − F5B | `payroll.trace.aWith` |
| `federal_tax_on_B` | Federal tax on the payment | tax(A_with) − tax(A_without) | `payroll.trace.federalTaxOnB` |
| `federal_tax_periodic` | Federal tax on the regular pay | regular federal tax | `payroll.trace.federalTaxPeriodic` |
| `federal_tax` | Federal tax deducted this pay | on B + periodic | `payroll.trace.federalTax` |
| `provincial_tax_on_B` | Provincial tax on the payment | tax(A_with) − tax(A_without) | `payroll.trace.provincialTaxOnB` |
| `provincial_tax_periodic` | Provincial tax on the regular pay | regular provincial tax | `payroll.trace.provincialTaxPeriodic` |
| `provincial_tax` | Provincial tax deducted this pay | on B + periodic | `payroll.trace.provincialTax` |

## Where it shows

- **Explain this deduction** drawer (wizard step 3, ⓘ next to each computed amount or `E`):
  `ExplainDrawer.tsx` — variable, label, value in the locale, formula reference, working, edition.
- **Per-employee breakdown** and **maxima badges** (`ReviewBreakdown.tsx`): CPP/QPP, EI/QPIP,
  income tax per employee; "CPP max reached" from `review.maxima` (the plan's traced `max`, or
  premiums YTD + room for EI / QPIP).
- **Variance panel** (`VariancePanel.tsx`, `review.variance`): net pay vs the last approved run, ±15 %.

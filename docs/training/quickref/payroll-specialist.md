# Quick reference — payroll specialist

## Before the first run

| Check | Where |
|---|---|
| CRA tables in force for the pay date | Payroll › Constants in use |
| Province of employment, TD1, direct deposit | People › employee |
| Salary or hourly rate on the schedule | People › employee › Pay |
| Year-to-date from the previous system | People › employee › YTD |
| Employee or contractor? | People › Worker classification (keep the evidence) |

## The pay run

**Draft → calculate → submit → approve → pay**

- Red pre-flight checks block *Next*; amber ones are warnings.
- *Recalculate* after any change (`Ctrl` + `Enter`).
- The approver can't be the preparer and needs a pay-run limit ≥ gross + employer cost.
- Posting needs the period typed exactly; a run posts once.

## After approval

| Output | Where |
|---|---|
| Direct-deposit file (CPA 005) | Pay run › Direct deposit |
| Pay stubs (current + YTD) | Payroll › Stubs |
| Payroll register and its tie-out to the journal | Payroll › Register |
| Source-deduction remittance and payment | Payroll › Remittances › *Pay* |

## Year end and leavers

ROE when someone leaves (Payroll › ROE) · T4, T4A, T5 and RL-1 slips (Payroll › Year-end
slips) · statutory holidays and vacation pay follow the province's rules.

SIN and bank numbers are always masked; reveal is logged.

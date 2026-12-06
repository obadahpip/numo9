# Earnings, deductions and benefits

Payroll settings › **Earnings, deductions & benefits** lists the pay item types of the
organisation; each employee's profile has a **Benefits** tab with the pay items paid or deducted on
every run. See the [treatment table](../payroll/pay-item-treatment.md) for how each system type is
taxed and reported.

## Pay item types

- **Tabs** group the types by category (earnings, pre-tax and post-tax deductions, taxable
  benefits, reimbursements, employer contributions) with their counts; `/` searches by name, code
  or slip box (type `34` to find the automobile benefit).
- **Chips** show the treatment in words: *Tax*, *QC tax*, *CPP/QPP*, *EI*, *QPIP*, *Vac*,
  *Non-cash*; deductions show what they reduce (*Reduces Tax*).
- **System types** are created for you. You can rename them, give them a GL account, reorder them
  or make them inactive, but their treatment, calculation and slip boxes stay as Numo9 seeded them.
- **New type** (`N`): name, code, category, calculation (fixed amount, hours × rate × multiplier,
  percentage of gross / regular / vacationable earnings), treatment and slip reporting. Choose the
  T4 box, the other-information code and the RL-1 box with the picker — search by number or words;
  ↑ ↓ Enter. Choose "Not reported on a slip" explicitly for non-taxable items. If something doesn't
  make sense (a taxable reimbursement, a non-cash benefit marked EI-insurable, a taxable benefit
  without its code), the editor says why and how to fix it.

## An employee's pay items

On the profile's **Benefits** tab, **Add pay item** (`A`): choose the type — its calculation decides
what you enter (an amount, hours and a rate, or a percentage) — the frequency (every pay, the first
pay of each month, or once) and the dates. A change is a new row: end the current item, then add
the new one (the audit log keeps both). Each item shows *Current*, *Scheduled* or *Ended*.

Pay items appear on a regular pay run as soon as it is populated and are worked out again at every
calculation. Off-cycle runs (bonus, termination, correction) take items by hand.

## Automobile benefit calculator

For the *Automobile standby & operating* type, **Open the automobile calculator**: owned or leased,
cost or lease cost, days available, personal and total kilometres, reimbursements, the 50 %
election. **Calculate** shows every step with its arithmetic and the edition the rates come from;
**Use** puts the amount per pay on the item and keeps the inputs, so each run recalculates with the
rates in force on its pay date.

## Employer contributions

Employer health tax and workers' compensation are added to every pay-run line in a province that
has a rate; the Ontario EHT rate is seeded unconfirmed — confirm or change it (and add your WSIB /
WCB rate) through the employer-rates API (`/payroll/employer-rates`; screen to come).

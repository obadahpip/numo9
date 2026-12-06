# Source-deduction remittances

Every posted pay run leaves money in the **payroll liability** accounts — the CPP, CPP2 and EI
withheld from employees, the employer's CPP, CPP2 and EI, and the income tax withheld. That money
belongs to the CRA and is paid with a **remittance** on a due date set by your **remitter type**.
People › **Remittances** shows what is owed for each remitting period, when it is due, and records
the payment.

## Your remitter type

The CRA assigns each payroll program account (**RP account**) a remitter type, printed on your
PD7A remittance voucher. Set it once (People › Remittances › Set remitter type, or Change remitter
type…):

| Type | Remitting period | Due date |
|---|---|---|
| Regular (monthly) | the calendar month | the 15th of the next month |
| Quarterly | the calendar quarter | the 15th of the month after the quarter |
| Accelerated — threshold 1 | the 1st–15th, and the 16th–end of month | the 25th of the same month; the 10th of the next month |
| Accelerated — threshold 2 | the 1st–7th, 8th–14th, 15th–21st, 22nd–end | the 3rd working day after the period |

- The RP account must be on Settings › Tax registrations first.
- A type starts on the first day of one of its periods (quarterly: January, April, July or October
  1st). When the CRA changes your type — usually from **January 1** — enter the new type with its
  start date: the current one ends the day before, and the history is kept.
- **Weekends and holidays.** A due date on a Saturday, Sunday or federal statutory holiday moves to
  the next business day (the CRA accepts a payment received then as on time): the November 15,
  2026 due date (a Sunday) becomes Monday, November 16; threshold 1's December 25, 2026 becomes
  Tuesday, December 29 (Christmas, then Boxing Day observed on the 28th). The list says "moved
  from …". For a year whose holiday calendar isn't loaded yet only weekends are moved, and the date
  says "holidays not checked for this year". Your organisation's own extra days off never move a
  CRA due date.
- The rules are data (seeded from the CRA's Employers' Guide T4001, chapter 8): the Platform
  Owner can correct them, and they stay "client to confirm" until confirmed.

## What a remittance contains

A remittance is created when the first pay run of its period is posted, and recalculated every
time a run is posted, marked paid or reversed. It belongs to the period of the run's **pay date**
(not of the work period): a run paid January 8 for December work is in January's remittance.

**Remittance amount = the liability postings (CPP, CPP2, EI — employee and employer — and income
tax) of the runs paid in the period.** It equals what those runs credited to CPP payable, EI
payable and Income tax withheld. A reversal run is counted on its own date with negative amounts.

The **PD7A-style summary** (open a remittance) shows what the CRA voucher asks for: **gross
payroll** in the period (earnings and taxable benefits), the **number of employees** in the last
pay period, and the amount by component — CPP, CPP2 and EI with the employee and employer shares,
and income tax — then what was paid and the balance. The runs of the period are listed with their
share of the amount.

**Québec.** QPP, QPIP and Québec income tax are owed to Revenu Québec, not the CRA: they are
shown apart ("owed to Revenu Québec on a separate remittance") and are never part of the CRA
amount. They are on the period's **Revenu Québec remittance**, listed next to the CRA one with the
same period and due date: QPP and QPP2 (employee and employer), QPIP (employee and employer),
Québec income tax and the employer's **Health Services Fund** contribution. The Health Services
Fund is set up as an employer contribution in Payroll settings (code `hsf`, the rate Revenu Québec
gives for your total payroll, Québec only); without it, the line stays at 0.00. Paying the Revenu
Québec remittance debits the QPP, QPIP, Québec tax and employer health tax payable accounts.

## Statuses and reminders

| Status | Meaning |
|---|---|
| ○ Open | the period hasn't ended yet, or there is nothing to remit |
| ● Due | the period ended; the due date hasn't passed; a balance is left |
| ⚠ Overdue | the due date passed and a balance is left |
| ✓ Paid | paid in full |

Owners, admins and payroll members get a reminder **7, 3 and 1 days** before the due date and an
**overdue** notice the day after — each once, in the app and by email per their notification
choices. The CRA charges penalties and interest on late remittances.

If a pay run (a bonus, a correction) is posted into a period you already paid, it **adds to that
period**: the remittance is recalculated, flagged "Recalculated after payment", and goes back to
Due or Overdue for the difference. Record a second payment for the balance; both stay in the
history.

## Paying

**Pay from Numo9** is visible but switched off — "available in Tax payments" (Phase 4). Until then,
pay in your bank or CRA My Business Account, then **Record payment…** on the remittance: the
confirmation or reference number, the payment date (not in the future) and the bank account it
was paid from. The amount defaults to the balance; a part payment is allowed.

Recording posts one **payment journal** on the payment date: debit CPP payable, EI payable and
Income tax withheld (split by what is still owed to each), credit the bank account. It is
recorded **once per reference** — entering the same reference again changes nothing — and the
audit log keeps who recorded it. If the payment takes the bank account below zero, Numo9 asks for
a reason, as for any payment. When tax payments arrive, Numo9 records the payment itself with the
CRA's confirmation number, through the same step.

## Calendars and dashboards

Each remittance's due date appears on the dashboard's deadlines widget ("Payroll remittance
<RP account>": due soon within 14 days, overdue) and is published to the deadline calendar every
time its due date, amount or status changes.

## Permissions and the product

Remittances need the **Payroll** product (`payroll.core.read` to see them, `payroll.core.write` to
change the type or record a payment). Permissions: "See source-deduction remittances"
(`payroll.remittances.view`), "Set the remitter type" (`payroll.remittances.manage`) and "Record
remittance payments" (`payroll.remittances.pay`). Changes are in the audit log (scope
`remittances`).

## For developers

App `numo9.remittances` (see the [data dictionary](../reference/data-dictionary.md#remittances)):
`models` (`RemitterProfile`, `RemittanceRule` — platform data —, `Remittance`,
`RemittanceReminder`, `RemittancePayment`), `profiles`, `schedule` (periods and due dates,
`BusinessDays` on the N-13 federal calendar), `aggregation` (amounts from `PayRunItem` by the N-02
kind / code convention; `AGENCY_COMPONENTS["rq"]` and `HSF_CODES` give the Revenu Québec rows,
N-07-T06; refreshed by a `post_save` receiver on `PayRun`), `summary` (`pd7a`;
`remitted_for_year` — the T4 Summary's remittances, `yearend.summaries.REMITTANCE_PROVIDERS["t4"]`), `status` (machine,
hourly job `numo9.remittances.daily`, reminders), `payments` (`mark_paid(remittance,
confirmation, bank_account)` — the **G-09 hook**, idempotent — and `record_payment`), `events`
(outbox event `payroll.remittance.deadline` and `DEADLINE_HOOKS` for O-04; the K-05 / V-04
deadlines provider). Endpoints: `GET /api/v1/o/<org>/payroll/remittances/`, `GET …/<id>`,
`POST …/<id>/payments`, `GET|POST …/profiles`.

# Pay schedules and pay runs

A **pay run** pays the employees of one **pay schedule** for one pay period, and posts one payroll
journal to the ledger. It goes through five steps — **Period → Hours & earnings → Review →
Approve → Post & pay** — with a summary on the side: gross pay, employee deductions, take-home
pay, employer cost, cash needed and the approval amount. (Steps 4 and 5 are available now; the
first three screens, the runs list and the period generator come with the next N-02 tasks.)

## Pay schedules

A schedule says how often people are paid: **weekly** (52 periods a year), **bi-weekly** (26),
**semi-monthly** (24: the 1st–15th and the 16th–end of month) or **monthly** (12). It has a first
period day, the **pay date** as a number of days after the period's last day (for example 6: a
period ending Saturday is paid the next Friday), and what happens when the pay date falls on a
weekend or statutory holiday (previous business day by default). The periods a year are the
figure income tax is annualised with (T4127 *P*): a year with 27 bi-weekly pay dates still uses
26. The periods themselves are computed from the first period day (never stored): each one ends
the day before the next starts, and the pay date is moved off weekends and the statutory holidays
of the schedule's province (or the organisation's). A year with a 27th bi-weekly (53rd weekly)
pay date is flagged on the schedule and on the run; a year without a holiday calendar is named,
never treated as "no holidays".

Each employee's **pay** — schedule, salary or hourly rate — is kept with its start and end
dates, so a raise is a new line from its day and the history shows old → new.

## Who a regular run pays

- **Employees** on the schedule who are employed on at least one day of the period. Contractors
  are never in a pay run (they are paid without source deductions, outside payroll). Someone
  terminated before the period starts is never added; someone who leaves during it is paid up to
  their termination day.
- **Salaried pay** is the annual salary ÷ the periods a year. Someone who **joins or leaves
  during the period** is paid for the calendar days employed: 61,000.00 ÷ 26 = 2,346.15 for a full
  bi-weekly period; hired on November 27 for the period November 22 – December 5 (9 of 14 days)
  → 1,508.24.
- **Hourly pay** is the standard hours of a period × the rate, pro-rated the same way, until
  timesheet hours replace them.

## Off-cycle runs

**Bonus**, **termination** and **correction** runs are paid outside the regular calendar: they
never use up a regular period, so a bonus run can cover the same days as the regular run. Bonus
and termination runs use the CRA **bonus method** for lump sums; a correction run uses the
periodic method, needs a note saying what it corrects, and may take back an overpayment.

## The rules of the lifecycle

- **Draft → calculated → submitted → approved → posted → paid.** Changing a calculated run marks
  it **out of date**: it must be recalculated before it can be submitted.
- **Approval limits.** Each person's pay-run approval limit (Settings › Approval limits) must
  cover the run's **approval amount: gross pay + employer cost**. Over the limit, the run is
  **sent to the next approver** — the people whose limit covers it are named and notified ("You
  can approve pay runs up to 20,000.00. This run (24,850.12) will be sent to Omar Haddad for
  approval."). Someone without a limit can't approve pay runs.
- **The person who prepared a run (created or submitted it) can't approve it.**
- **Posting** creates one **payroll journal** dated the **pay date**: for each employee, the gross
  wages expense of their department, the employer contributions, each liability control account
  (CPP, EI, income tax withheld…) and net pay clearing — every line with the employee as contact
  and the department as tracking. To post, type the run number in the confirmation. A pay date on
  or before the **Payroll lock date** is refused ("This pay run can't be posted because the Payroll
  lock date is …"), and so is a run whose accounts aren't mapped.
- **A run posts once.** Clicking twice, or a request sent again, returns the first result.
- **Corrections never edit a posted run**: **Reverse run** posts the mirror journal, creates a
  reversal run with every amount negated, and voids the original — its period is then free for a
  corrected run.

## GL mapping

Payroll → Payroll settings › GL mapping says which account each part of the journal posts to:
gross wages expense (per department if you like), employer contributions expense (the gross wages
account when not set), each liability control account and net pay clearing (a clearing account or
the bank account). Liabilities you don't map use the chart's payroll accounts (CPP payable, EI
payable, Income tax withheld, Wages payable…); gross wages must be mapped.

## Permissions and the product

Pay runs need the **Payroll** product (`payroll.core.read` to see a run, `payroll.core.write` to
change anything). Permissions: "See pay runs" (`payroll.runs.view`), "Prepare pay runs"
(`payroll.runs.prepare`: create, change hours and earnings, calculate, submit, discard), "Manage
pay schedules" (`payroll.schedules.manage`), "Approve pay runs" (`payroll.runs.approve`, plus an
approval limit; also sends back) and "Post approved pay runs" (`payroll.runs.post`: post, mark
paid, reverse). Every step is in the audit log (scope `payroll`), with who did it and the
amounts.

## For developers

Models: `numo9.payroll.run_models` (see the [data dictionary](../reference/data-dictionary.md#payroll-runs)).
Services: `runs` (state machine, edits, `CALCULATORS` hook for the statutory engine N-04),
`population`, `offcycle` (`calculation_flags(run)` for N-04), `approvals`, `glmap`, `posting`,
`reversal`, `audit`, `periods` (period generator), `preflight` (pre-flight checks; TD1 seam
`register_td1_lookup` for M-04-T04). Endpoints under `/api/v1/o/<org>/payroll/`: `schedules`
(GET, POST), `schedules/preview` (POST), `schedules/<id>` (GET, PATCH, DELETE),
`schedules/<id>/periods` (`?year=` or `?from=&count=`); `runs` (GET with filters and status
counts, POST regular or off-cycle), `runs/<id>` (GET, DELETE discards), `runs/<id>/lines` (GET,
PATCH changes all-or-none), `runs/<id>/preflight`, and POST `calculate` (population, then the
registered calculators), `submit`, `approve`, `send-back`, `post` (`confirmation`, optional
`idempotency_key`), `mark-paid`, `reverse` (`reason`, optional `date`).

# Vacation and statutory holiday pay rules

How Numo9 computes **statutory holiday pay** (holiday pay, premium for hours worked on a holiday)
and **vacation pay** (accrual, payout) in pay runs — N-13, Phase 3. Every province's rule is
**data, never code** (phase plan §0): the statutory holiday calendars (`StatHolidayCalendar`),
the stat-pay rules (`StatPayRule`) and the vacation minimums (`ProvincialLeaveRule`, M-03) are
effective-dated tables seeded from the statutes below and **flagged "client to confirm" until the
client confirms each province** (phase plan §1.5, risk "rule ambiguity → client confirmation
recorded per province"). Numo9 computes and shows the amount; the employer remains responsible for
applying its employment-standards obligations (Agreement 15.1).

Canadian terms throughout (gap 31): *vacation*, *vacation pay*, *statutory holiday pay* — never
"annual leave".

## Statutory holiday pay rules (seed `stat_pay_rules.json`, version 2026-1, from 2026-01-01)

Read by the eligibility evaluator (`numo9.holidays.eligibility`), the calculator
(`numo9.holidays.statpay`) and the premium (`numo9.holidays.premium`). No province is named in the
code: each column is a parameter of the rule.

| Jurisdiction | Eligibility (all must hold) | Holiday pay | Hours worked on the holiday (× regular rate) | Substitute day | Source | Client confirmed |
|---|---|---|---|---|---|---|
| Ontario | last scheduled day before and first after; no no-show on the holiday | regular wages + vacation pay in the 4 weeks before the holiday's week ÷ 20 | 1.50×; not eligible 1.50× | yes | Employment Standards Act, 2000 (Ontario), ss. 24, 26, 27, 29; ontario.ca — Your guide to the ESA: public holidays | No (seeded) |
| British Columbia | employed 30 days; worked 15 of the 30 days before; no no-show on the holiday | regular wages + commission + vacation pay + holiday pay + paid sick leave in the 30 days before the holiday ÷ days worked (average day's pay) | 1.50× (2.00× after 12 h); not eligible 1.00× | no | Employment Standards Act (British Columbia), ss. 44, 45, 46, 48; gov.bc.ca — Qualify for / Calculate statutory holiday pay | No (seeded) |
| Alberta | worked 30 of the 365 days before; regular work day (5 of 9 weeks); last scheduled day before and first after; no no-show on the holiday | regular wages + commission + vacation pay + holiday pay in the 4 weeks before the holiday ÷ days worked (average day's pay) | 1.50×; not eligible 1.50× | yes | Employment Standards Code (Alberta), ss. 25–30; alberta.ca — General holidays and general holiday pay | No (seeded) |
| Quebec | last scheduled day before and first after; no no-show on the holiday | regular wages + vacation pay + holiday pay in the 4 weeks before the holiday's week ÷ 20 | 1.00×; not eligible 1.00× | yes | Act respecting labour standards (CQLR c. N-1.1), ss. 60–65; National Holiday Act (CQLR c. F-1.1); cnesst.gouv.qc.ca — Jours fériés | No (seeded) |
| Quebec — commission | last scheduled day before and first after; no no-show on the holiday | regular wages + commission + vacation pay + holiday pay in the 12 weeks before the holiday's week ÷ 60 | 1.00×; not eligible 1.00× | yes | Act respecting labour standards (CQLR c. N-1.1), s. 62 para. 2 | No (seeded) |
| Nova Scotia | worked 15 of the 30 days before; last scheduled day before and first after; no no-show on the holiday | regular wages + commission in the 30 days before the holiday ÷ days worked (average day's pay) | 1.50×; not eligible 1.50× | yes | Labour Standards Code (Nova Scotia), ss. 39–44; novascotia.ca — Holiday pay | No (seeded) |
| Manitoba | last scheduled day before and first after; no no-show on the holiday | regular wages + commission + vacation pay + holiday pay in the 4 weeks before the holiday ÷ 20 | 1.50×; not eligible 1.50× | yes | The Employment Standards Code (Manitoba), ss. 21–27; gov.mb.ca — General holidays fact sheet | No (seeded) |
| Saskatchewan | employed on the holiday | regular wages + commission + vacation pay + holiday pay in the 4 weeks before the holiday ÷ 20 | 1.50×; not eligible 1.50× | no | The Saskatchewan Employment Act, ss. 2-31 – 2-34; saskatchewan.ca — Paying employees for public holidays | No (seeded) |
| Federal (Canada Labour Code) | no no-show on the holiday | regular wages + holiday pay in the 4 weeks before the holiday's week ÷ 20 | 1.50×; not eligible 1.50× | yes | Canada Labour Code, R.S.C. 1985, c. L-2, Part III, ss. 196–198; canada.ca — Annual vacations and general holidays | No (seeded) |
| Federal (Canada Labour Code) — commission | employed 84 days; no no-show on the holiday | regular wages + commission + holiday pay in the 12 weeks before the holiday's week ÷ 60 | 1.50×; not eligible 1.50× | yes | Canada Labour Code, R.S.C. 1985, c. L-2, s. 196(2) | No (seeded) |

Notes:

- **Window** — "weeks before the holiday's week" counts whole work weeks (the week starts on
  Sunday unless the employer's work week says otherwise); "days / weeks before the holiday" end the
  day before it. Overtime is in no seeded rule.
- **Holiday worked** — eligible: the multiplier × hours × regular rate **plus** the holiday pay;
  with a substitute day (where allowed): straight time now and the holiday pay on the substitute
  day; not eligible: the "not eligible" multiplier only.
- **Pending** — when the first scheduled day after the holiday hasn't happened yet when the run is
  calculated, the holiday pay is held (shown, not paid) until a later calculation.
- Jurisdictions **without a seeded rule** (NB, NL, PE, NT, NU, YT): the run panel says so ("No
  statutory holiday pay rule … enter the pay by hand if it is owed") — no amount is invented.
  Their calendars are seeded (N-13-T02); rules follow with N-13-T12 or on the client's request.

## How a pay run uses them (N-13-T09)

For each regular run, `numo9.holidays.payrun` finds the holidays whose **day off** (the observed
day of a weekend holiday) falls in the period, for each province of employment in the run (the
organisation's own calendar changes applied). For each employee and holiday:

| Input | Where it comes from |
|---|---|
| Rule | The province's `StatPayRule` in force on the holiday |
| Scheduled days | Monday–Friday without statutory days off, within the employee's employment dates |
| Days worked | Every scheduled day up to the calculation day, except approved leave (paid → paid days off, unpaid → excused) and the days the officer marks *absent without reason* on the panel |
| Hours worked on the holiday, substitute day | Recorded on the panel (`HolidayAttendance`) |
| Earnings in the window | Earning items of the employee's posted runs overlapping the window + the current run, spread over each run's calendar days and mapped by code (salary / hourly / retro → regular, overtime / double time → overtime, commission, vacation pay, statutory holiday pay, holiday premium, sick pay, other) |
| Regular rate | The hourly rate; for a salary, annual salary ÷ (hours per period × pay periods, else 1,950 h) |

Generated stub lines (replaced at every calculation, never doubled): **"Statutory holiday pay ·
<holidays>"** (system type `stat_holiday_pay`) for eligible employees taking the day off — a
**salaried** employee's salary already pays the day off, so the panel shows their holiday pay "In
salary" and adds nothing — and **"Holiday premium"** (code `holiday_premium`) for hours worked.

## Vacation pay (N-13-T07, T08)

The vacation % comes from the employee's vacation **leave policy** (M-03): the jurisdiction's
minimum for the years of service on the period's last day, or the policy's own (never lower) rate
— see [Leave policies](../user-guide/leave-policies.md) for the minimums by province.

- **Vacationable earnings** — the line's earnings whose pay item type is *vacationable* (N-03
  flags: salary, hours, overtime, commission, statutory holiday pay, retro pay…; not a
  discretionary bonus, a taxable benefit or the vacation pay itself).
- **Accrual** — when a run is **posted**, each employee's vacation balance gets one accrual entry:
  vacation % × vacationable earnings in dollars (and hours worked × % in hours), source key
  `payrun:<run id>` — once, however often the run is saved. A reversal run (voiding the original)
  adds the opposite adjustment.
- **Payout mode** — chosen on the vacation policy (`vacation_pay_mode`):

| Mode | What the stub pays | What the balance does |
|---|---|---|
| Accrue and pay when vacation is taken (`when_taken`, default) | For the vacation days taken in the period: bank $ × days taken ÷ days in the bank (all of it when the days use the bank up). A salaried employee's continuing salary for those days counts as vacation pay: only the top-up above it is a stub line | Accrues each run; the payout entry removes the whole share |
| Pay with every pay (`each_period`) | The run's accrual, "Vacation pay 4 % of 2,615.38" (unless the employee has an N-03 vacation pay item, which is paid instead) | Accrual and payout cancel: the dollar balance stays at zero; time still accrues |
| On termination (any mode) | A termination run, or a regular run in which the termination date falls: everything left in the balance + this run's accrual, "Vacation pay on termination" | The whole dollar balance and the remaining days are paid out |

## Provincial fixtures (N-13-T12)

`backend/tests/fixtures/compliance/payroll/stat_vacation/` holds one YAML file per jurisdiction
(ON, BC, AB, QC, NS, federal) with scenarios whose expected amounts are worked **by hand** from the
seeded rules above and the statute cited in each file — the arithmetic is written next to each
scenario. `tests/test_holidays_provincial_fixtures.py` runs them through the real services:

| Jurisdiction | Statutory holiday pay scenarios | Vacation pay scenario |
|---|---|---|
| ON | Canada Day worked 7.5 h: (3,300.00 + 132.00) ÷ 20 = 171.60 + 247.50 premium; absent the day after → nothing; not eligible and worked → 1.5× only | 6 % (5 years) of 2,550.00 = 153.00; termination pays bank + accrual 525.00 |
| BC | average day's pay 3,240.00 ÷ 18 = 180.00, 13 h worked: 1.5× to 12 h then 2× = 480.00; hired 15 days before → regular pay only | 6 % of 2,816.00 (hours + holiday pay) = 168.96; payout 245.76 |
| AB | average daily wage (3,000.00 + 120.00) ÷ 20 = 156.00; under 30 days worked and not a regular work day → 1.5× only | 6 % of 5,000.00 = 300.00; payout 650.00 |
| QC | (3,800.00 + 200.00 Fête nationale indemnity) ÷ 20 = 200.00, worked 8 h at 1.0× → 400.00; absent the day before → nothing | 6 % (3 years) of 1,075.00 = 64.50; payout 124.50 |
| NS | (2,400.00 + 300.00 commission) ÷ 20 days = 135.00 + 6 h × 1.5; paid on 12 of 30 days → not eligible | 6 % (8 years) of 2,400.00 = 144.00; payout 204.00 |
| Federal | new employee, 1,000.00 ÷ 20 = 50.00 + 300.00 premium; Labour Day 4,400.00 ÷ 20 = 220.00 (vacation pay and overtime out) | 8 % (10 years) of 3,225.00 = 258.00; payout 1,378.00 |

A changed rule (client confirmation below) means re-working the affected fixture by hand first.

## Client confirmation

Every seeded calendar and rule carries `client_confirmed = false` and its statute as `source`.
Screens show it: the calendar editor's chip "Seeded from … · client to confirm" and the run
panel's amber "Review" note ("the stat-pay rule of ON is seeded and not yet confirmed by the
client — you can still calculate").

To record the client's confirmation of a province (Platform Owner, after the client's written
confirmation): `StatHolidayCalendar.confirm(on=<date>)` and `StatPayRule.confirm(on=<date>)` set
`client_confirmed` and `confirmed_on`; a changed rule is a **new effective-dated version** (the
old one gets `effective_to`), so runs already posted are never recomputed. Keep the client's
confirmation (email or signed note) with the project records and list it here:

| Province | Calendar confirmed | Stat-pay rule confirmed | Vacation minimum confirmed | Reference |
|---|---|---|---|---|
| ON | — | — | — | pending |
| BC | — | — | — | pending |
| AB | — | — | — | pending |
| QC | — | — | — | pending |
| NS | — | — | — | pending |
| MB | — | — | — | pending |
| SK | — | — | — | pending |
| Federal | — | — | — | pending |

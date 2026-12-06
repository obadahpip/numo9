# Statutory holiday pay and vacation pay — provincial fixtures (N-13-T12)

One file per jurisdiction (ON, BC, AB, QC, NS, federal). Every expected value is worked **by
hand** from the seeded rules — `numo9/holidays/data/stat_pay_rules.json` (N-13-T03: eligibility,
lookback window, included earnings, divisor, premium multipliers) and the M-03 provincial vacation
rules (`ProvincialLeaveRule`, % by years of service) — and from the statute cited at the top of
each file; the arithmetic is written next to each scenario. Nothing here is produced by the engine.
`tests/test_holidays_provincial_fixtures.py` runs every scenario through the real services:

- `stat_pay` — one employee and one holiday through `numo9.holidays.premium.holiday_pay_for`
  (eligibility → amount → premium). Attendance: a Monday–Friday schedule without the
  jurisdiction's holidays (`scheduled_work_days`) from 10 weeks before the holiday (or the hire
  date) to 2 weeks after, every scheduled day worked except `absent` (no reason) and `excused`;
  the holiday is a worked day when `hours_worked` > 0. Earnings: each `earnings` row's amount is
  spread evenly over the worked days inside the rule's lookback window (or put on its `day`).
  `expect` gives the status, reason codes, window, days worked (average-day rules), the stat
  pay amount, the holiday pay paid now, the premium and the total.
- `vacation` — the vacation pay accrual of one pay period (N-13-T07: vacation % of the line's
  vacationable earnings, N-03 item flags — a discretionary bonus is not vacationable), posted
  into the bank, then the employee is terminated and a termination run pays the bank + its own
  accrual (N-13-T08, "Vacation pay on termination").

Edit only with the client's confirmation of the provincial rules (phase plan §1.5). Amounts are
rounded half up to the cent.

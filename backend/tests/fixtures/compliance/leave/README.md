# Leave accrual compliance fixtures (M-03-T15)

One file per jurisdiction (ON, BC, AB, QC, NS, federal). Expected values are written **by hand**
from the employment-standards statute cited in each file (vacation pay % and weeks by years of
service), not produced by the engine. `tests/test_leave_compliance.py` runs every scenario
against the accrual service (M-03-T05) and the seeded `ProvincialLeaveRule` rows (M-03-T02).
Edit only with the client's confirmation of the provincial rules (phase plan §1.5).

- `accruals` — one pay period of a policy that follows the rule (each pay period, a percentage
  of earnings): hours of leave = hours worked × %, vacation pay = earnings × % (rounded to the
  cent / hundredth of an hour, half up); the rate is the one in force on the period's last day.
- `grants` — a yearly grant of the rule's weeks × 5 days on 1 January.
- `next_step` — the next change by years of service, seen on the day `seen_on`.

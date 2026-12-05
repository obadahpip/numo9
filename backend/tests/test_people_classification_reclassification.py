"""N-11-T12 — reclassify an employee as a contractor mid-year; YTD retained; next run excludes
deductions.

What exists on this branch and is tested here (functional scenario, Ravi Singh, Ontario,
bi-weekly pay dates in 2026):
- the questionnaire → suggestion → user's determination (contractor from 1 Jul 2026, decided on
  23 Nov 2026 … and a second scenario decided ahead, on 15 Jun);
- the record the year-to-date amounts hang on is untouched: same Worker row (id, public id,
  employee number, SIN, hire date), same open employment period, same province history, status
  still active, no record of the worker deleted or rewritten — so whatever N-02 / N-04 store per
  worker for the year (runs, lines, YTD) stays with him;
- the treatment every pay date resolves to (``payroll_treatment``) — the value a pay run must read:
  statutory deductions and T4 up to the last pay date before 1 Jul, no CPP / EI / income tax
  withholding, T4A box 048 and no regular run from the first pay date on or after it, also in 2027;
- reclassifying back (contractor → employee) later in the year.

Not executable yet: "next run excludes deductions" with a real pay run — pay runs (N-02) and the
statutory calculation (N-04) are built by other deliverables; they must call
``numo9.people.classification.payroll_treatment(worker, pay_date)`` (N-11-T06 enforces it).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.people import classification, lifecycle, pii, provinces
from numo9.people.classification_engine import apply_suggestion
from numo9.people.models import EmploymentPeriod, WorkerProvinceHistory, WorkerStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import SIN_B, worker

pytestmark = pytest.mark.django_db
D = dt.date
FIXTURE = Path(__file__).parent / "fixtures" / "classification" / "cra_v1_scenarios.json"
SCENARIOS = {
    s["name"].split(" ")[0]: s["answers"] for s in json.loads(FIXTURE.read_text())["scenarios"]
}
#: Bi-weekly Friday pay dates of 2026 from 9 Jan (26 pay dates).
PAY_DATES = [D(2026, 1, 9) + dt.timedelta(days=14 * i) for i in range(26)]
EFFECTIVE = D(2026, 7, 1)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def dana() -> User:
    return User.objects.create_user(
        email="dana@mapleandpine.ca", password="x" * 12, name="Dana Owen"
    )


@pytest.fixture
def ravi(org: Organisation) -> Any:
    row = worker(
        org, legal_first_name="Ravi", legal_last_name="Singh", email="ravi@example.ca", sin=SIN_B
    )
    with org_context(org):
        lifecycle.activate(row)
        provinces.change_province(row, "BC", D(2026, 4, 1), today=D(2026, 11, 23))
    row.refresh_from_db()
    return row


def snapshot(row: Any) -> dict[str, Any]:
    row.refresh_from_db()
    return {
        "pk": row.pk,
        "public_id": row.public_id,
        "employee_number": row.employee_number,
        "sin": pii.plain_sin(row),
        "hire_date": row.hire_date,
        "status": row.status,
        "periods": list(
            EmploymentPeriod.objects.filter(worker=row).values_list("pk", "start_date", "end_date")
        ),
        "provinces": list(
            WorkerProvinceHistory.objects.filter(worker=row).values_list(
                "pk", "province", "effective_from", "effective_to"
            )
        ),
    }


def reclassify(row: Any, user: User, outcome: str, day: dt.date, today: dt.date) -> Any:
    draft = classification.start_assessment(row)
    answers = SCENARIOS["Ravi"] if outcome == "contractor" else SCENARIOS["warehouse"]
    for code, value in answers.items():
        classification.answer(draft, code, value)
    apply_suggestion(draft)
    return classification.determine(
        draft, outcome, day, "Mid-year change of contract", user, today=today
    )


def test_mid_year_reclassification_keeps_the_record_and_switches_the_treatment(
    org: Organisation, ravi: Any, dana: User
) -> None:
    with org_context(org):
        before = snapshot(ravi)
        done = reclassify(ravi, dana, "contractor", EFFECTIVE, today=D(2026, 11, 23))
        after = snapshot(ravi)
        assert after == before  # YTD anchor: same worker, periods, provinces, SIN, status
        ravi.refresh_from_db()
        assert ravi.type == "contractor" and ravi.status == WorkerStatus.ACTIVE
        assert done.previous_type == "employee" and done.treatment == "no_withholding"

        treatments = {day: classification.payroll_treatment(ravi, day) for day in PAY_DATES}
        employee_dates = [d for d, t in treatments.items() if t.code == "statutory"]
        contractor_dates = [d for d, t in treatments.items() if t.code == "no_withholding"]
        assert employee_dates[-1] == D(2026, 6, 26) and len(employee_dates) == 13
        assert contractor_dates[0] == D(2026, 7, 10) and len(contractor_dates) == 13
        for day in employee_dates:
            t = treatments[day]
            assert (t.withhold_cpp_qpp, t.withhold_ei, t.withhold_income_tax, t.slip) == (
                True,
                True,
                True,
                "T4",
            )
        next_run = treatments[contractor_dates[0]]  # the next run after the change
        assert not (
            next_run.withhold_cpp_qpp or next_run.withhold_ei or next_run.withhold_income_tax
        )
        assert (next_run.slip, next_run.t4a_box, next_run.regular_run_allowed) == (
            "T4A",
            "048",
            False,
        )
        assert classification.payroll_treatment(ravi, D(2027, 1, 8)).code == "no_withholding"
        # The province history (BC from 1 Apr) is still what the earlier T4 months need.
        assert provinces.province_on(ravi, D(2026, 3, 31)) == "ON"
        assert provinces.province_on(ravi, D(2026, 6, 26)) == "BC"
        assert (
            AuditEvent.objects.filter(
                action="people.classification.determined", object_id=str(ravi.public_id)
            ).count()
            == 1
        )


def test_decided_ahead_then_reclassified_back(org: Organisation, ravi: Any, dana: User) -> None:
    with org_context(org):
        reclassify(ravi, dana, "contractor", EFFECTIVE, today=D(2026, 6, 15))
        ravi.refresh_from_db()
        assert ravi.type == "employee"  # decided ahead: still an employee on 15 Jun
        assert classification.payroll_treatment(ravi, D(2026, 6, 26)).code == "statutory"
        classification.sync_worker_type(ravi, today=EFFECTIVE)
        ravi.refresh_from_db()
        assert ravi.type == "contractor"
        back = reclassify(ravi, dana, "employee", D(2026, 10, 1), today=D(2026, 10, 1))
        assert back.previous_type == "contractor"
        codes = [classification.payroll_treatment(ravi, d).code for d in PAY_DATES]
        assert codes.count("statutory") == 13 + 7  # Jan–Jun and the 7 pay dates from 2 Oct
        assert codes.count("no_withholding") == 6  # 10 Jul … 18 Sep
        ravi.refresh_from_db()
        assert ravi.type == "employee"
        assert [h.determination for h in classification.determinations(ravi)] == [
            "employee",
            "contractor",
        ]

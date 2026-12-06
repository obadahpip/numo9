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

- with pay runs (N-02) and the statutory engine (N-04) on the branch: the 12 regular runs paid
  before 1 Jul withhold CPP / EI / income tax; the next run (paid 10 Jul) leaves him out, and a
  line of his already in it (added before the determination) is calculated with no statutory
  deduction; the year to date with the employer is retained — the sum of the earlier lines,
  unchanged by the reclassification and by the next run (``numo9.payroll.statutory.ytd``).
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


def test_next_run_excludes_deductions_and_ytd_is_retained(
    org: Organisation, ravi: Any, dana: User
) -> None:
    """N-11-T12 completed: real pay runs and the statutory engine (N-02 / N-04, N-11-T06)."""
    import io
    from decimal import Decimal

    from django.core.management import call_command

    from numo9.payroll import constants as constants_module
    from numo9.payroll.models import PayRunItem, PayRunLine
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import calculate
    from numo9.payroll.statutory.ytd import ytd_for
    from tests.payroll_run_helpers import schedule, worker_pay

    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    sched = schedule(org)
    worker_pay(org, ravi, sched)
    with org_context(org):
        reclassify(ravi, dana, "contractor", EFFECTIVE, today=D(2026, 11, 23))
    # Bi-weekly periods from Sun 4 Jan, paid the Friday after: 12 pay dates before 1 Jul.
    starts = [D(2026, 1, 4) + dt.timedelta(days=14 * k) for k in range(13)]
    runs = [
        calculate(create_regular_run(sched, start, start + dt.timedelta(days=13)))
        for start in starts[:12]
    ]
    assert runs[-1].pay_date == D(2026, 6, 26)
    codes = {"cpp", "ei", "federal_tax", "provincial_tax"}
    with org_context(org):
        for run in runs:  # an employee on every one of them
            line = PayRunLine.objects.get(run=run, worker=ravi)
            assert codes <= set(line.items.values_list("code", flat=True)), run.pay_date
        earlier = PayRunItem.objects.filter(line__worker=ravi, code__in=["cpp", "ei"])
        paid = {
            code: sum((i.amount for i in earlier if i.code == code), Decimal("0"))
            for code in ("cpp", "ei")
        }
        gross = sum(
            (row.gross for row in PayRunLine.objects.filter(worker=ravi)), Decimal("0")
        )  # the first period is pro-rated (hired Mon 5 Jan)
    with org_context(org):
        before = ytd_for(ravi, org, D(2026, 7, 10))
    assert (before.cpp, before.ei, before.lines) == (paid["cpp"], paid["ei"], 12)
    assert before.pensionable == gross and paid["cpp"] > 0
    # The next run, paid 10 July: he is a contractor — left out of the regular run …
    following = create_regular_run(sched, starts[12], starts[12] + dt.timedelta(days=13))
    assert following.pay_date == D(2026, 7, 10)
    with org_context(org):
        assert not following.lines.filter(worker=ravi).exists()
        # … and a line of his already in a run (added before the determination) gets no
        # CPP, EI or income tax at all.
        line = PayRunLine.objects.create(
            organisation=org, run=following, worker=ravi, province="BC"
        )
        PayRunItem.objects.create(
            organisation=org, line=line, kind="earning", code="fees", amount=Decimal("2615.38")
        )
    calculate(following)
    with org_context(org):
        line.refresh_from_db()
        assert set(line.items.values_list("code", flat=True)) == {"fees"}
        assert line.net == line.gross == Decimal("2615.38")
    # YTD retained: the earlier lines still make up his year with the employer, unchanged.
    with org_context(org):
        after = ytd_for(ravi, org, D(2026, 7, 24))
    assert (after.cpp, after.ei, after.cpp_employer) == (
        before.cpp,
        before.ei,
        before.cpp_employer,
    )
    assert after.federal_tax == before.federal_tax and after.lines == 13

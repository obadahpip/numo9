"""N-05-T02 — stub data assembler: current + YTD per item, vacation balance.

Acceptance: values = run line (every current amount is the line's item, the net is the line's net
to the cent). Also: sections in order (statutory first, provincial label with the province),
YTD = posted runs of the tax year up to the pay date with this run (voided + reversal, drafts,
other years, later pay dates and other workers left out), an item paid earlier in the year listed
with 0.00 current, two items of one code in one row, the vacation balance after the pay from the
leave ledger with this run's accrual, the masked deposit account / cheque, employer section
optional, ``assemble_run`` = ``assemble`` per line, JSON form.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from typing import Any

import pytest

from numo9.leave import ledger
from numo9.leave.models import EntryKind
from numo9.payroll.reversal import reverse
from numo9.payroll.stub_data import assemble, assemble_run
from numo9.tenancy.context import org_context
from tests.leave_helpers import policy
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import (
    ER,
    MAYA,
    E,
    R,
    S,
    add_line,
    new_run,
    posted,
    posted_run,
    stub_org,
)
from tests.people_helpers import department, worker

pytestmark = pytest.mark.django_db
DEC_11 = dt.date(2026, 12, 11)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = stub_org()
    team = payroll_team(org)
    maya = worker(
        org,
        status="active",
        employee_number="E-0007",
        address_line1="48 Elm Avenue",
        city="Toronto",
        province="ON",
        postal_code="M4W 1N4",
    )
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc@mapleandpine.ca",
        status="active",
        language="fr-ca",
    )
    return {"org": org, "team": team, "maya": maya, "luc": luc, **team}


def sec(data: Any, key: str) -> Any:
    found = data.section(key)
    assert found is not None, key
    return found


def amounts(data: Any, section: str) -> list[tuple[str, str, str]]:
    found = sec(data, section)
    return [(row.code, f"{row.current:.2f}", f"{row.ytd:.2f}") for row in found.rows]


def test_values_equal_the_run_line(ctx: dict[str, Any]) -> None:
    ops = department(ctx["org"], "OPS", "Operations")
    pay_run = new_run(ctx["org"], DEC_11, run_type="correction")
    line = add_line(pay_run, ctx["maya"], MAYA, hours="75.00", department=ops)
    pay_run = posted(pay_run, ctx["team"])
    line.refresh_from_db()
    data = assemble(line)
    assert data.net == line.net == Decimal("1892.57")
    assert (data.gross, data.deductions, data.benefits, data.employer_contributions) == (
        line.gross,
        line.employee_deductions,
        line.benefits,
        line.employer_contributions,
    )
    with org_context(ctx["org"]):
        by_code = {item.code: item.amount for item in line.items.all()}
    for section in data.sections:
        for row in section.rows:
            assert row.current == by_code[row.code], row.code
    assert [s.key for s in data.sections] == ["earnings", "benefits", "deductions", "employer"]
    # statutory first in the CRA order, then other deductions; the province on its tax
    assert [r.label for r in sec(data, "deductions").rows] == [
        "CPP contributions",
        "EI premiums",
        "Federal income tax",
        "Provincial income tax (ON)",
        "rrsp",
    ]
    assert sec(data, "deductions").current == Decimal("722.81")
    salary = sec(data, "earnings").rows[0]
    assert (salary.label, salary.quantity) == ("Regular salary", Decimal("75.00"))
    assert data.employee.name == "Maya Chen" and data.employee.number == "E-0007"
    assert data.employee.department == "Operations"
    assert data.employee.address == ("48 Elm Avenue", "Toronto ON M4W 1N4")
    assert data.employer.name == "Maple & Pine Supply Co."
    assert (data.run_number, data.pay_date, data.province) == (pay_run.number, DEC_11, "ON")
    # only this run in 2026: YTD = current
    assert data.gross_ytd == data.gross and data.net_ytd == data.net
    assert all(row.ytd == row.current for s in data.sections for row in s.rows)


def test_year_to_date_counts_posted_runs_of_the_year_up_to_the_pay_date(
    ctx: dict[str, Any],
) -> None:
    org, team, maya, luc = ctx["org"], ctx["team"], ctx["maya"], ctx["luc"]
    # counted: a March bonus and a November pay
    posted_run(
        org, team, [(maya, [(E, "bonus", "1000.00"), (S, "cpp", "59.50")])], dt.date(2026, 3, 13)
    )
    posted_run(org, team, [(maya, MAYA), (luc, MAYA)], dt.date(2026, 11, 27))
    # left out: a voided run and its reversal, a calculated-only run, last year, a later pay date
    voided = posted_run(org, team, [(maya, [(E, "salary", "500.00")])], dt.date(2026, 6, 5))
    reverse(voided, team["dana"], "Paid to the wrong employee")
    from tests.payroll_stub_helpers import approve_run

    approve_run(_run_with(org, maya, dt.date(2026, 12, 4)), team)
    posted_run(org, team, [(maya, [(E, "salary", "999.00")])], dt.date(2025, 12, 12))
    later = posted_run(org, team, [(maya, [(E, "salary", "777.00")])], dt.date(2026, 12, 18))
    # this run
    pay_run = new_run(org, DEC_11)
    line = add_line(pay_run, maya, MAYA)
    pay_run = posted(pay_run, team)
    data = assemble(line)
    assert amounts(data, "earnings") == [
        ("salary", "2615.38", "5230.76"),
        ("bonus", "0.00", "1000.00"),  # paid in March only: still listed
    ]
    deductions = {code: (cur, ytd) for code, cur, ytd in amounts(data, "deductions")}
    assert deductions["cpp"] == ("147.61", "354.72")  # 59.50 + 2 × 147.61
    assert deductions["rrsp"] == ("150.00", "300.00")
    assert data.gross_ytd == Decimal("6230.76")
    assert data.net_ytd == Decimal("1892.57") * 2 + Decimal("1000.00") - Decimal("59.50")
    assert data.deductions_ytd == Decimal("722.81") * 2 + Decimal("59.50")
    # the later run's stub counts this one
    with org_context(org):
        later_line = later.lines.get()
    assert assemble(later_line).gross_ytd == Decimal("6230.76") + Decimal("777.00")


def _run_with(org: Any, who: Any, day: dt.date) -> Any:
    pay_run = new_run(org, day)
    add_line(pay_run, who, [(E, "salary", "321.00")])
    return pay_run


def test_two_items_of_one_code_make_one_row_and_reimbursements_have_a_section(
    ctx: dict[str, Any],
) -> None:
    pay_run = new_run(ctx["org"], DEC_11)
    line = add_line(
        pay_run,
        ctx["maya"],
        [
            (E, "stat_holiday_pay", "104.62"),
            (E, "stat_holiday_pay", "104.62"),
            (R, "mileage", "42.10"),
            (ER, "ei_employer", "4.10"),
            (S, "ei", "2.93"),
        ],
    )
    data = assemble(line)
    assert amounts(data, "earnings") == [("stat_holiday_pay", "209.24", "209.24")]
    assert amounts(data, "reimbursements") == [("mileage", "42.10", "42.10")]
    assert data.reimbursements == Decimal("42.10")
    assert data.net == line.net == Decimal("209.24") - Decimal("2.93") + Decimal("42.10")
    assert [s.key for s in assemble(line, include_employer=False).sections] == [
        "earnings",
        "deductions",
        "reimbursements",
    ]


def test_vacation_balance_after_the_pay(ctx: dict[str, Any]) -> None:
    org, maya = ctx["org"], ctx["maya"]
    vacation = policy(org)
    with org_context(org):
        ledger.post(
            maya,
            vacation,
            EntryKind.ACCRUAL,
            effective_date=dt.date(2026, 6, 30),
            days=Decimal("8"),
            amount=Decimal("1307.75"),
        )
        ledger.post(
            maya,
            vacation,
            EntryKind.TAKEN,
            effective_date=dt.date(2026, 8, 14),
            days=Decimal("-1"),
            amount=Decimal("0"),
        )
        ledger.post(
            maya,
            vacation,
            EntryKind.ACCRUAL,
            effective_date=dt.date(2027, 1, 15),  # after the pay date: not counted
            days=Decimal("1"),
        )
    pay_run = new_run(org, DEC_11)
    line = add_line(pay_run, maya, MAYA)
    with org_context(org):
        ledger.post(
            maya,
            vacation,
            EntryKind.ACCRUAL,
            effective_date=DEC_11,
            days=Decimal("0"),
            hours=Decimal("0"),
            amount=Decimal("104.62"),
            source_key=f"payrun:{pay_run.pk}",
        )
    data = assemble(line)
    assert data.vacation is not None
    assert data.vacation.policy == "Vacation (Ontario)"
    assert data.vacation.days == Decimal("7")
    assert data.vacation.amount == Decimal("1412.37")
    assert data.vacation.accrued_amount == Decimal("104.62")
    # Luc has no vacation policy entries but the policy applies: zero balance, no dollars
    other = add_line(pay_run, ctx["luc"], MAYA)
    luc = assemble(other).vacation
    assert luc is not None and luc.days == 0 and luc.amount is None


def test_no_vacation_policy_means_no_vacation_block(ctx: dict[str, Any]) -> None:
    pay_run = new_run(ctx["org"], DEC_11)
    assert assemble(add_line(pay_run, ctx["maya"], MAYA)).vacation is None


def test_deposit_account_is_masked_or_cheque(ctx: dict[str, Any]) -> None:
    from numo9.people.models import Worker

    org, maya, luc = ctx["org"], ctx["maya"], ctx["luc"]
    with org_context(org):
        row = Worker.objects.get(pk=maya.pk)
        row.bank_institution, row.bank_transit, row.bank_account = "004", "12345", "1234567"
        row.pay_method = "direct_deposit"
        row.save()
        other = Worker.objects.get(pk=luc.pk)
        other.pay_method = "cheque"
        other.save()
    pay_run = new_run(org, DEC_11)
    add_line(pay_run, maya, MAYA)
    add_line(pay_run, luc, MAYA)
    stubs = {s.employee.name: s for s in assemble_run(pay_run)}
    assert (stubs["Maya Chen"].pay_method, stubs["Maya Chen"].deposit_account) == (
        "direct_deposit",
        "•••• 4567",
    )
    assert (stubs["Luc Tremblay"].pay_method, stubs["Luc Tremblay"].deposit_account) == (
        "cheque",
        "",
    )
    text = json.dumps([s.as_dict() for s in stubs.values()])
    assert "1234567" not in text and "12345" not in text


def test_assemble_run_matches_assemble_per_line_and_serialises(ctx: dict[str, Any]) -> None:
    pay_run = new_run(ctx["org"], DEC_11)
    lines = [add_line(pay_run, ctx["luc"], MAYA), add_line(pay_run, ctx["maya"], MAYA)]
    together = assemble_run(pay_run)
    assert [s.employee.name for s in together] == ["Maya Chen", "Luc Tremblay"]  # by last name
    by_line = {s.line_id: s.as_dict() for s in together}
    for line in lines:
        assert assemble(line).as_dict() == by_line[line.pk]
    body = json.loads(json.dumps(by_line[lines[1].pk]))
    assert body["totals"]["net"] == "1892.57"
    assert body["employee"]["language"] == "en-ca"
    assert body["sections"][2]["rows"][0] == {
        "key": "statutory:cpp:",
        "kind": "statutory",
        "code": "cpp",
        "label": "CPP contributions",
        "current": "147.61",
        "ytd": "147.61",
        "quantity": None,
        "rate": None,
    }

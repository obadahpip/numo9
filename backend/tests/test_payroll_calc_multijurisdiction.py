"""N-04-T20 — multi-jurisdiction: province change mid-year uses the province on the pay date; YTD
per employer; Quebec ↔ another province CPP / QPP year to date.

Acceptance (unit, fixture): an Ontario → British Columbia move — the run paid before the move is
taxed with Ontario's tables, the run paid after with British Columbia's, and the CPP / EI year to
date carries over (one employer). Also: a move recorded after the worker was added to a run is
picked up at calculation (province on the pay date); a move out of / into Quebec converts the other
plan's contributions toward the new plan's maximum (T4127: DQ × CPP rate ÷ QPP rate), CPP2 / QPP2
add up.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import constants_for
from numo9.payroll.models import PayRunLine
from numo9.payroll.population import create_regular_run
from numo9.payroll.statutory.dto import YTD, CalcInput, GrossBases
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.orchestrator import calculate_run
from numo9.people import td1
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import employee, schedule

pytestmark = pytest.mark.django_db
D = Decimal
MARCH = (dt.date(2026, 3, 1), dt.date(2026, 3, 14))  # paid Friday 20 March
APRIL = (dt.date(2026, 3, 29), dt.date(2026, 4, 11))  # paid Friday 17 April


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def line_of(run: Any) -> PayRunLine:
    with org_context(run.organisation):
        found: PayRunLine = PayRunLine.objects.get(run=run)
        return found


def items_of(line: PayRunLine) -> dict[str, Decimal]:
    with org_context(line.organisation):
        return {i.code: i.amount for i in line.items.all()}


def big(province: str, ytd: YTD, pay: str = "10000.00") -> CalcInput:
    amount = D(pay)
    return CalcInput(
        pay_date=dt.date(2026, 9, 11),
        province=province,
        quebec=province == "QC",
        periods=26,
        gross=GrossBases(amount, amount, amount, amount, amount if province == "QC" else D("0")),
        ytd=ytd,
    )


def test_ontario_to_british_columbia_move_fixture(editions: None) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    ravi = employee(org, sched, "Ravi", "Singh", date_of_birth=dt.date(1988, 5, 2))
    march = calculate_run(create_regular_run(sched, *MARCH))
    with org_context(org):
        change_province(ravi, "BC", dt.date(2026, 4, 1))
    april = calculate_run(create_regular_run(sched, *APRIL))
    before, after = line_of(march), line_of(april)
    assert (march.pay_date, april.pay_date) == (dt.date(2026, 3, 20), dt.date(2026, 4, 17))
    assert (before.province, after.province) == ("ON", "BC")
    first, second = items_of(before), items_of(after)
    # The same salary: CPP / EI identical, provincial tax by each province's tables.
    assert first["salary"] == second["salary"] == D("2615.38")
    assert (first["cpp"], first["ei"]) == (second["cpp"], second["ei"])
    assert first["provincial_tax"] != second["provincial_tax"]
    on_tax = calculate_line(
        CalcInput.from_dict(before.trace["inputs"]), constants_for(march.pay_date, "ON")
    )
    bc_inputs = CalcInput.from_dict(after.trace["inputs"])
    bc_tax = calculate_line(bc_inputs, constants_for(april.pay_date, "BC"))
    assert on_tax.provincial.total == first["provincial_tax"]
    assert bc_tax.provincial.total == second["provincial_tax"]
    assert after.trace["provincial"]["jurisdiction"] == "BC"
    # YTD per employer: the Ontario pay counts toward the BC pay's maxima.
    assert bc_inputs.province == "BC" and bc_inputs.ytd.cpp == first["cpp"]
    assert bc_inputs.ytd.ei == first["ei"] and bc_inputs.ytd.pensionable == D("2615.38")
    assert bc_inputs.ytd.employer == org.pk
    # Both snapshots name the edition of their province.
    assert march.constants_snapshot["editions"].keys() == {"ON"}
    assert april.constants_snapshot["editions"].keys() == {"BC"}


def test_move_recorded_after_the_line_was_added(editions: None) -> None:
    from numo9.payroll.offcycle import create_off_cycle_run
    from numo9.payroll.runs import add_item

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    ravi = employee(org, sched, "Ravi", "Singh")
    bonus = create_off_cycle_run(org, "bonus", dt.date(2026, 4, 17), workers=[ravi], note="Q1")
    row = line_of(bonus)
    assert row.province == "ON"  # snapshot when added
    with org_context(org):
        add_item(row, kind="earning", code="bonus", amount=D("1000.00"))
        change_province(ravi, "BC", dt.date(2026, 4, 1))
    calculate_run(bonus)
    row.refresh_from_db()
    assert row.province == "BC" and row.trace["provincial"]["jurisdiction"] == "BC"


def test_moved_out_of_quebec_qpp_counts_toward_the_cpp_maximum(editions: None) -> None:
    on = constants_for(dt.date(2026, 9, 11), "ON")
    assert on.other_pension is not None and on.other_pension.plan == "QPP"
    result = calculate_line(
        big("ON", YTD(qpp=D("3000.00"), pensionable=D("50000")), "40000.00"), on
    )
    # T4127: C = 4,230.45 − [3,000 × 0.0595 ÷ 0.063 + 0] = 4,230.45 − 2,833.33 = 1,397.12.
    assert result.trace.value("D_other", "cpp") == D("2833.33")
    assert result.contributions.pension == D("1397.12")
    assert "cpp" in result.contributions.maxima_reached
    entry = result.trace.get("D_other", "cpp")
    assert entry is not None and entry.note == "payroll.calc.pension_plan_change"


def test_moved_into_quebec_cpp_counts_toward_the_qpp_maximum(editions: None) -> None:
    qc = constants_for(dt.date(2026, 9, 11), "QC")
    assert qc.other_pension is not None and qc.other_pension.plan == "CPP"
    result = calculate_line(
        big("QC", YTD(cpp=D("2000.00"), pensionable=D("40000")), "40000.00"), qc
    )
    # 2,000 × 0.063 ÷ 0.0595 = 2,117.65 → room 4,479.30 − 2,117.65 = 2,361.65.
    assert result.trace.value("D_other", "qpp") == D("2117.65")
    assert result.contributions.plan == "QPP" and result.contributions.pension == D("2361.65")


def test_second_additional_contributions_add_up_across_plans(editions: None) -> None:
    on = constants_for(dt.date(2026, 9, 11), "ON")
    ytd = YTD(qpp=D("4479.30"), qpp2=D("300.00"), pensionable=D("82000"))
    result = calculate_line(big("ON", ytd), on)
    # CPP2 room: 416.00 − (0 + 300 × 0.04 ÷ 0.04) = 116.00 (earnings above W are larger).
    assert result.trace.value("D2_other", "cpp2") == D("300.00")
    assert result.contributions.pension2 == D("116.00")
    # The base maximum was reached in Quebec: 4,479.30 × 0.0595 ÷ 0.063 = 4,230.45 → no CPP.
    assert result.contributions.pension == 0


def test_no_move_no_conversion(editions: None) -> None:
    on = constants_for(dt.date(2026, 9, 11), "ON")
    result = calculate_line(big("ON", YTD(cpp=D("1000.00"))), on)
    assert result.trace.get("D_other", "cpp") is None
    assert result.contributions.pension == D("586.99")  # 0.0595 × (10,000 − 134.61)

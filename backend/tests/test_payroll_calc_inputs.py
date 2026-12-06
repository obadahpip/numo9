"""N-04-T02 — input DTO assembly: gross by base, P, TD1 claims, exemptions, YTD slot.

Acceptance (unit): the ``CalcInput`` is built from a pay-run line. Also: the pure pieces (bases →
gross / deductions, the CPP / QPP age window and PM incl. 29 February, the CPT30 election and
disability seams), P from the run's or the worker's schedule (``payroll.calc.no_periods``), the
TD1 default and a captured TD1, contractor treatment, the reduced EI rate seam and the JSON
round-trip of the DTO.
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
from numo9.payroll.runs import PayRunRefused, calculate
from numo9.payroll.statutory import inputs
from numo9.payroll.statutory.dto import YTD, CalcInput, Deductions, GrossBases
from numo9.payroll.statutory.inputs import (
    StatutoryRecord,
    assemble,
    deductions_from,
    gross_from,
    pension_status,
)
from numo9.people import td1
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import assign
from tests.payroll_run_helpers import PAY_DATE, PERIOD, employee, run, schedule

D = Decimal


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


@pytest.fixture
def org(db: Any) -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


# ---- pure pieces -------------------------------------------------------------------------------


BASES = {
    "province": "ON",
    "gross_cash": "2615.38",
    "taxable_benefits": "300.00",
    "taxable_federal": "2795.38",
    "taxable_provincial": "2795.38",
    "pre_tax_federal": "120.00",
    "pre_tax_provincial": "120.00",
    "pensionable": "2915.38",
    "insurable": "2615.38",
    "qpip_insurable": "0.00",
}


def test_gross_adds_back_the_pre_tax_deductions() -> None:
    gross = gross_from(BASES)
    assert gross == GrossBases(
        taxable_federal=D("2915.38"),
        taxable_provincial=D("2915.38"),
        pensionable=D("2915.38"),
        insurable=D("2615.38"),
        qpip_insurable=D("0.00"),
        gross_cash=D("2615.38"),
        taxable_benefits=D("300.00"),
    )


def test_deductions_split_union_dues_from_rrsp() -> None:
    record = StatutoryRecord(prescribed_zone_deduction=D("4015"), lsvcc=D("1000"))
    found = deductions_from(BASES, (D("20.00"), D("20.00")), record)
    assert (found.rpp_rrsp, found.union_dues) == (D("100.00"), D("20.00"))
    assert (found.rpp_rrsp_provincial, found.union_dues_provincial) == (D("100.00"), D("20.00"))
    assert (found.prescribed_zone, found.lsvcc, found.authorised) == (D("4015"), D("1000"), D("0"))


@pytest.mark.parametrize(
    ("born", "pay_date", "reason", "months"),
    [
        (dt.date(1990, 3, 15), dt.date(2026, 6, 5), "", 12),
        # Turns 18 on 10 May 2026: contributes from 1 June → PM 7.
        (dt.date(2008, 5, 10), dt.date(2026, 5, 29), "under_age", 7),
        (dt.date(2008, 5, 10), dt.date(2026, 6, 1), "", 7),
        # Turns 70 on 20 August 2026: contributes through August → PM 8.
        (dt.date(1956, 8, 20), dt.date(2026, 8, 31), "", 8),
        (dt.date(1956, 8, 20), dt.date(2026, 9, 4), "over_age", 8),
        # Born 29 February: the 18th birthday falls on 28 February 2026.
        (dt.date(2008, 2, 29), dt.date(2026, 3, 6), "", 10),
        (dt.date(2012, 1, 1), dt.date(2026, 3, 6), "under_age", 0),
    ],
)
def test_cpp_age_window_and_pm(
    editions: None, born: dt.date, pay_date: dt.date, reason: str, months: int
) -> None:
    constants = constants_for(pay_date, "ON")
    assert pension_status(born, StatutoryRecord(), constants, pay_date) == (reason, months)


def test_quebec_uses_the_qpp_age_limits(editions: None) -> None:
    constants = constants_for(dt.date(2026, 9, 4), "QC")
    born = dt.date(1956, 8, 20)  # 70 in August 2026: QPP continues (limit 73)
    assert pension_status(born, StatutoryRecord(), constants, dt.date(2026, 9, 4)) == ("", 12)


def test_election_and_disability_stop_the_month_after(editions: None) -> None:
    constants = constants_for(dt.date(2026, 6, 5), "ON")
    born = dt.date(1960, 1, 1)
    election = StatutoryRecord(pension_election_on=dt.date(2026, 4, 14))
    assert pension_status(born, election, constants, dt.date(2026, 4, 30)) == ("", 4)
    assert pension_status(born, election, constants, dt.date(2026, 5, 1)) == ("election", 4)
    disability = StatutoryRecord(pension_disability_from=dt.date(2026, 2, 1))
    assert pension_status(None, disability, constants, dt.date(2026, 6, 5)) == ("disability", 2)


def test_missing_age_figure_is_named(editions: None) -> None:
    constants = constants_for(dt.date(2026, 6, 5), "ON")
    misc = dict(constants.federal_misc)
    misc.pop("cpp_min_age")
    from dataclasses import replace

    broken = replace(constants, federal_misc=misc)
    with pytest.raises(Exception) as caught:
        pension_status(dt.date(1990, 1, 1), StatutoryRecord(), broken, dt.date(2026, 6, 5))
    assert "cpp_min_age" in str(caught.value)


def test_calc_input_json_round_trip() -> None:
    value = CalcInput(
        pay_date=dt.date(2026, 12, 11),
        province="ON",
        periods=26,
        gross=GrossBases(taxable_federal=D("2615.38"), pensionable=D("2615.38")),
        deductions=Deductions(union_dues=D("20.00"), extra={"ON_x": D("1.5")}),
        ytd=YTD(tax_year=2026, cpp=D("3000.12"), lines=24),
        ei_employer_multiplier=D("1.2"),
        warnings=("people.td1.missing",),
    )
    data = value.as_dict()
    assert data["gross"]["taxable_federal"] == "2615.38" and data["pay_date"] == "2026-12-11"
    assert CalcInput.from_dict(data) == value
    assert value.tax_year == 2026


# ---- assembly from a run line ------------------------------------------------------------------


def _calculated_line(org: Organisation, **worker_fields: Any) -> PayRunLine:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen", date_of_birth=dt.date(1990, 3, 15), **worker_fields)
    assign(org, maya, "rrsp", amount="100.00")
    assign(org, maya, "union_dues", amount="20.00")
    pay_run = create_regular_run(sched, *PERIOD)
    calculate(pay_run)
    with org_context(org):
        found: PayRunLine = PayRunLine.objects.select_related("worker", "run").get(run=pay_run)
        return found


def test_dto_built_from_a_run_line(editions: None, org: Organisation) -> None:
    line = _calculated_line(org)
    with org_context(org):
        found = assemble(line.run, line)
    assert (found.pay_date, found.province, found.quebec, found.periods) == (
        PAY_DATE,
        "ON",
        False,
        26,
    )
    assert found.worker_id == line.worker_id and found.line_id == line.pk
    assert found.gross.taxable_federal == D("2615.38")  # before the pre-tax deductions
    assert found.gross.pensionable == D("2615.38") and found.gross.insurable == D("2615.38")
    assert (found.deductions.rpp_rrsp, found.deductions.union_dues) == (D("100.00"), D("20.00"))
    assert found.td1.federal.code == "1" and found.td1.federal.tc == D("16452")
    assert found.td1.federal.defaulted and found.td1.provincial.jurisdiction == "ON"
    assert "people.td1.missing" in found.warnings
    assert found.exemptions.contributes_to_pension and found.exemptions.pays_ei
    assert found.exemptions.pensionable_months == 12
    assert found.ytd == YTD(tax_year=2026, employer=org.pk)
    assert found.ei_employer_multiplier is None
    assert found.flags.run_type == "regular" and not found.flags.bonus_method


def test_captured_td1_and_additional_tax(editions: None, org: Organisation) -> None:
    line = _calculated_line(org)
    with org_context(org):
        td1.capture(line.worker, "FED", 2026, "16452", additional_tax=D("25.00"))
        td1.capture(line.worker, "ON", 2026, "0")
        found = assemble(line.run, line)
    assert found.td1.federal.tc == D("16452") and not found.td1.federal.defaulted
    assert found.td1.additional_tax == D("25.00")
    assert (found.td1.provincial.code, found.td1.provincial.tc) == ("0", D("0"))
    assert "people.td1.missing" not in found.warnings


def test_seams_supply_status_and_reduced_ei_rate(editions: None, org: Organisation) -> None:
    line = _calculated_line(org)

    def status(worker: Any, day: dt.date) -> StatutoryRecord:
        return StatutoryRecord(ei_exempt=True, authorised_deductions=D("1200"))

    def reduced(organisation: Any, day: dt.date) -> Decimal:
        return D("1.226")

    inputs.register_record_source(status)
    inputs.register_ei_rate_source(reduced)
    try:
        with org_context(org):
            found = assemble(line.run, line)
    finally:
        inputs.unregister_record_source(status)
        inputs.unregister_ei_rate_source(reduced)
    assert found.exemptions.ei_exempt and not found.exemptions.pays_ei
    assert found.deductions.authorised == D("1200")
    assert found.ei_employer_multiplier == D("1.226")


def test_off_cycle_run_without_schedule_uses_the_workers(editions: None, org: Organisation) -> None:
    line = _calculated_line(org)
    bonus = run(org, None, run_type="bonus", tax_method="bonus")
    with org_context(org):
        other = PayRunLine.objects.create(
            organisation=org, run=bonus, worker=line.worker, province="ON"
        )
        found = assemble(bonus, other)
    assert found.periods == 26 and found.flags.off_cycle and found.flags.bonus_method


def test_no_schedule_anywhere_is_refused(editions: None, org: Organisation) -> None:
    from tests.people_helpers import worker

    lone = worker(org, legal_first_name="Luc", email="luc@mapleandpine.ca")
    bonus = run(org, None, run_type="bonus")
    with org_context(org):
        line = PayRunLine.objects.create(organisation=org, run=bonus, worker=lone, province="ON")
        with pytest.raises(PayRunRefused) as caught:
            assemble(bonus, line)
    assert caught.value.code == "payroll.calc.no_periods"


def test_contractor_withholds_nothing(editions: None, org: Organisation) -> None:
    from numo9.people.classification import payroll_treatment
    from tests.people_helpers import worker

    contractor = worker(org, type="contractor", email="c@example.ca")
    constants = constants_for(PAY_DATE, "ON")
    with org_context(org):
        assert not payroll_treatment(contractor, PAY_DATE).withhold_income_tax
        found = inputs.exemptions_for(contractor, PAY_DATE, constants, StatutoryRecord())
    assert not (found.withhold_pension or found.withhold_ei or found.withhold_tax)
    assert found.pension_exempt_reason == "not_withheld"

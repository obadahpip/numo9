"""N-03-T08 — taxable-benefit service: benefits add to the taxable and pensionable bases, not to
EI insurable earnings when non-cash; Québec variants.

Acceptance (unit, fixtures): a non-cash benefit increases tax and CPP bases, not EI. Also: pre-tax
deductions reduce the income-tax bases only, cash allowances are insurable, board and lodging is
insurable only with cash pay, a taxable employer RRSP match, reimbursements outside the bases,
Québec (provincial = Québec taxable, QPIP kept; a Québec-only benefit ignored elsewhere with a
warning), the "no cash pay" warning, and the bases stored on the line at calculation.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.benefits import bases_for, record_bases
from numo9.payroll.items import apply_pay_items
from numo9.payroll.models import PayItemKind, PayRunItem, PayRunLine
from numo9.payroll.runs import CALCULATORS, calculate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import system_types
from tests.payroll_run_helpers import run
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def make_line(org: Organisation, province: str, rows: list[tuple[str, str]]) -> PayRunLine:
    """A line with items (system type code, amount)."""
    types = system_types(org)
    pay_run = run(org, None, run_type="bonus")
    with org_context(org):
        line = PayRunLine(organisation=org, run=pay_run, worker=worker(org), province=province)
        line.save()
        for sort, (code, amount) in enumerate(rows):
            kind = types[code]
            PayRunItem.objects.create(
                organisation=org,
                line=line,
                kind=kind.kind,
                code=code,
                item_type=kind,
                amount=D(amount),
                sort=sort,
            )
        line.recompute()
        line.save()
        return line


def amounts(line: PayRunLine) -> dict[str, Any]:
    with org_context(line.organisation):
        return bases_for(line).as_dict()


def test_non_cash_benefit_increases_tax_and_cpp_not_ei(org: Organisation) -> None:
    line = make_line(org, "ON", [("salary", "2000.00"), ("automobile", "300.00")])
    b = amounts(line)
    assert (b["gross_cash"], b["taxable_benefits"]) == ("2000.00", "300.00")
    assert (b["taxable_federal"], b["taxable_provincial"]) == ("2300.00", "2300.00")
    assert b["pensionable"] == "2300.00"
    assert b["insurable"] == "2000.00"  # the benefit isn't insurable
    assert b["qpip_insurable"] == "0.00" and b["quebec"] is False
    assert b["vacationable"] == "2000.00" and b["warnings"] == []


def test_wireframe_example_pre_tax_deductions(org: Organisation) -> None:
    """Maya's next run (frame n03-492): taxable 2,751.90, CPP 2,930.67, EI 2,615.38."""
    line = make_line(
        org,
        "ON",
        [
            ("salary", "2615.38"),
            ("automobile", "296.89"),
            ("group_term_life", "18.40"),
            ("rrsp", "150.00"),
            ("union_dues", "28.77"),
            ("charitable_donations", "10.00"),  # post-tax: reduces nothing
        ],
    )
    b = amounts(line)
    assert b["pre_tax_federal"] == b["pre_tax_provincial"] == "178.77"
    assert b["taxable_federal"] == b["taxable_provincial"] == "2751.90"
    assert b["pensionable"] == "2930.67" and b["insurable"] == "2615.38"


def test_cash_allowance_board_and_lodging_rrsp_match_reimbursement(org: Organisation) -> None:
    with_cash = make_line(
        org,
        "ON",
        [
            ("salary", "1000.00"),
            ("allowance", "100.00"),  # cash: insurable
            ("housing", "200.00"),  # board and lodging with cash pay: insurable
            ("rrsp_match", "50.00"),  # taxable employer contribution
            ("eht", "19.50"),  # employer cost only
            ("expense_reimbursement", "45.60"),
        ],
    )
    b = amounts(with_cash)
    assert b["gross_cash"] == "1100.00" and b["taxable_benefits"] == "250.00"
    assert b["taxable_federal"] == "1350.00" and b["pensionable"] == "1350.00"
    assert b["insurable"] == "1350.00" and b["reimbursements"] == "45.60"
    no_cash = make_line(org, "ON", [("housing", "200.00"), ("automobile", "100.00")])
    b = amounts(no_cash)
    assert b["insurable"] == "0.00" and b["taxable_federal"] == "300.00"
    assert b["warnings"] == ["payroll.benefit.no_cash"]


def test_quebec_variants(org: Organisation) -> None:
    line = make_line(
        org,
        "QC",
        [
            ("salary", "2000.00"),
            ("automobile", "300.00"),
            ("qc_private_health", "40.00"),
            ("rrsp", "100.00"),
        ],
    )
    b = amounts(line)
    assert b["quebec"] is True
    assert b["taxable_federal"] == "2200.00"  # 2,000 + 300 − 100 (QC health: Québec only)
    assert b["taxable_provincial"] == "2240.00"  # Québec taxable: 2,000 + 300 + 40 − 100
    assert b["pensionable"] == "2340.00"  # QPP
    assert b["qpip_insurable"] == "2340.00"  # benefits are QPIP-insurable
    assert b["insurable"] == "2000.00"  # EI: cash only
    ontario = make_line(org, "ON", [("salary", "2000.00"), ("qc_private_health", "40.00")])
    b = amounts(ontario)
    assert b["taxable_provincial"] == "2000.00" and b["pensionable"] == "2000.00"
    assert b["warnings"] == ["payroll.benefit.quebec_only"]


def test_items_without_type_take_the_kind_default(org: Organisation) -> None:
    line = make_line(org, "ON", [])
    with org_context(org):
        for kind, code, amount in (
            (PayItemKind.EARNING, "shift_premium", "100.00"),
            (PayItemKind.BENEFIT, "gift_card", "50.00"),
            (PayItemKind.DEDUCTION, "parking", "20.00"),
        ):
            PayRunItem.objects.create(
                organisation=org, line=line, kind=kind, code=code, amount=D(amount)
            )
    b = amounts(line)
    assert b["taxable_federal"] == "150.00" and b["pensionable"] == "150.00"
    assert b["insurable"] == "100.00" and b["pre_tax_federal"] == "0.00"


def test_bases_stored_on_the_line_at_calculation(org: Organisation) -> None:
    # After the pay items (and the automatic employer contributions, N-03-T11), before N-04.
    assert CALCULATORS.index(apply_pay_items) < CALCULATORS.index(record_bases)
    line = make_line(org, "ON", [("salary", "2000.00"), ("group_term_life", "18.40")])
    calculate(line.run)
    line.refresh_from_db()
    assert line.bases["taxable_federal"] == "2018.40" and line.bases["insurable"] == "2000.00"

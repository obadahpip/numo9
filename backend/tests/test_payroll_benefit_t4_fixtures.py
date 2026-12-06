"""N-03-T15 — fixture set: one employee per benefit (and reported deduction) type → expected T4
boxes.

Acceptance: each benefit lands in the correct T4 box / code. Every employee is paid one pay of
10,000.00 salary (box 14, EI-insurable, pensionable) plus 1,000.00 of one N-03 system type,
posted through the N-02 services (the item takes the type, its kind follows the type: a cash
allowance is an earning, group term life a non-cash benefit, the RRSP match an employer
contribution). The T4 is built by the N-08 aggregator (``numo9.yearend.t4``); the 2026 editions are
loaded for the caps (none is reached). Hand-computed expectations, from the treatment table
(``docs/payroll/pay-item-treatment.md``) and the box mapping (``box_codes.reporting_of``):

=====================  ======================================================================
type                   expected T4 boxes (besides 24 = EI-insurable, 26 = pensionable)
=====================  ======================================================================
group_term_life        14 11,000.00 + code 40 1,000.00; non-cash: 24 10,000.00, 26 11,000.00
automobile             14 11,000.00 + code 34 1,000.00; non-cash: 24 10,000.00, 26 11,000.00
housing                14 11,000.00 + code 30 1,000.00; board and lodging with cash pay in the
                       same pay: 24 11,000.00, 26 11,000.00
allowance              14 11,000.00 + code 40 1,000.00; cash: 24 11,000.00, 26 11,000.00
rrsp_match             14 11,000.00 + code 40 1,000.00; taxable employer contribution, insurable
                       and pensionable: 24 11,000.00, 26 11,000.00
commission             14 11,000.00 + code 42 1,000.00; 24 11,000.00, 26 11,000.00
union_dues             14 10,000.00, box 44 1,000.00 (pre-tax: no change to 24 / 26)
charitable_donations   14 10,000.00, box 46 1,000.00
rrsp                   14 10,000.00 only (not reported: the carrier issues the receipt)
expense_reimbursement  14 10,000.00 only (non-taxable)
workers_comp           14 10,000.00 only (employer cost, not reported)
qc_private_health      Québec employee: not on the T4 (RL-1 box J) — 14 10,000.00, 24 10,000.00;
                       pensionable and QPIP-insurable: 26 11,000.00, 56 11,000.00
=====================  ======================================================================
"""

from __future__ import annotations

import datetime as dt
import io
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.tenancy.context import org_context
from numo9.yearend.models import Slip, SlipType
from tests.payroll_item_helpers import system_types
from tests.payroll_run_helpers import payroll_team
from tests.people_helpers import worker
from tests.yearend_helpers import payroll_org, posted_pay, slip_year

pytestmark = pytest.mark.django_db

PAY = dt.date(2026, 6, 12)
BASE = {"14": "10000.00", "24": "10000.00", "26": "10000.00"}


def raised(*codes: str, **extra: str) -> dict[str, str]:
    """BASE with 14 at 11,000.00, the listed boxes at 11,000.00 and ``extra`` (code → amount)."""
    boxes = {**BASE, "14": "11000.00"}
    boxes.update(dict.fromkeys(codes, "11000.00"))
    boxes.update(extra)
    return boxes


#: type code → (province, expected boxes) — the table of the module docstring.
EXPECTED: dict[str, tuple[str, dict[str, str]]] = {
    "group_term_life": ("ON", raised("26", **{"40": "1000.00"})),
    "automobile": ("ON", raised("26", **{"34": "1000.00"})),
    "housing": ("ON", raised("24", "26", **{"30": "1000.00"})),
    "allowance": ("ON", raised("24", "26", **{"40": "1000.00"})),
    "rrsp_match": ("ON", raised("24", "26", **{"40": "1000.00"})),
    "commission": ("ON", raised("24", "26", **{"42": "1000.00"})),
    "union_dues": ("ON", {**BASE, "44": "1000.00"}),
    "charitable_donations": ("ON", {**BASE, "46": "1000.00"}),
    "rrsp": ("ON", dict(BASE)),
    "expense_reimbursement": ("ON", dict(BASE)),
    "workers_comp": ("ON", dict(BASE)),
    "qc_private_health": ("QC", {**BASE, "26": "11000.00", "56": "11000.00"}),
}


@pytest.fixture
def slips() -> dict[str, dict[str, str]]:
    from numo9.yearend.t4 import build_t4_slips

    org = payroll_org()
    team = payroll_team(org)
    types = system_types(org)
    people: dict[str, Any] = {}
    for n, (code, (province, _boxes)) in enumerate(EXPECTED.items()):
        person = worker(
            org,
            legal_first_name=code.replace("_", " ").title().replace(" ", "")[:30],
            legal_last_name=f"Fixture{n:02d}",
            email=f"fixture{n:02d}@mapleandpine.ca",
            province_of_employment=province,
        )
        people[code] = person
        posted_pay(
            org,
            team,
            person,
            [("earning", "salary", "10000.00"), (types[code].kind, code, "1000.00")],
            PAY,
        )
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    year = slip_year(org)
    build_t4_slips(year)
    with org_context(org):
        found = {
            s.worker_id: s
            for s in Slip.objects.filter(slip_year=year, slip_type=SlipType.T4, is_current=True)
        }
    assert {s.province for s in found.values()} == {"ON", "QC"}
    return {code: found[person.pk].boxes for code, person in people.items()}


def test_each_benefit_lands_in_the_correct_box_and_code(slips: dict[str, dict[str, str]]) -> None:
    wrong = {code: boxes for code, boxes in slips.items() if boxes != EXPECTED[code][1]}
    assert wrong == {}
    assert len(slips) == len(EXPECTED) == 12


def test_the_mapping_behind_the_fixture() -> None:
    """The boxes the fixture expects are the types' own mapping (``reporting_of``)."""
    from numo9.payroll.box_codes import reporting_of

    org = payroll_org()
    types = system_types(org)
    t4 = {
        code: [c for slip, c in reporting_of(types[code]) if slip == "T4"]
        for code in EXPECTED
        if not types[code].not_reported
    }
    assert t4 == {
        "group_term_life": ["14", "40"],
        "automobile": ["14", "34"],
        "housing": ["14", "30"],
        "allowance": ["14", "40"],
        "rrsp_match": ["14", "40"],
        "commission": ["14", "42"],
        "union_dues": ["44"],
        "charitable_donations": ["46"],
        "qc_private_health": [],
    }

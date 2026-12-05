"""N-01-T01 — ``PayrollConstants``: a frozen value object of Decimals built from edition rows.

Acceptance: instantiates from edition rows. Also: CPP/CPP2/EI outside Quebec, QPP/QPP2/QC EI/QPIP
for Quebec, federal and provincial brackets and claim codes, immutability, JSON form.
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal

import pytest

from numo9.payroll.constants import PayrollConstants
from numo9.payroll.editions import upload_edition
from numo9.payroll.models import PayrollEdition, PayrollError
from numo9.payroll.seed import SEED_FILES

pytestmark = pytest.mark.django_db


@pytest.fixture
def edition() -> PayrollEdition:
    path = SEED_FILES[0]
    result = upload_edition(path.read_bytes(), path.name)
    assert result.edition is not None
    return result.edition


def test_instantiates_from_edition_rows(edition: PayrollEdition) -> None:
    on = PayrollConstants.from_edition(edition, "ON")
    assert on.edition_id == edition.pk and on.edition_name == "T4127 January 2026"
    assert on.tax_year == 2026 and not on.quebec
    assert on.pension.plan == "CPP"
    assert on.pension.ympe == Decimal("74600") and on.pension.basic_exemption == Decimal("3500")
    assert on.pension.rate == Decimal("0.0595")
    assert on.pension.max_contribution == Decimal("4230.45")
    assert on.pension.second_rate == Decimal("0.04") and on.pension.yampe == Decimal("85000")
    assert on.pension.second_max_contribution == Decimal("416")
    assert on.ei.rate == Decimal("0.0163") and on.ei.mie == Decimal("68900")
    assert on.ei.max_premium == Decimal("1123.07") and on.ei.employer_multiplier == Decimal("1.4")
    assert on.qpip is None
    assert [b.rate for b in on.federal_brackets][0] == Decimal("0.14")
    assert on.federal_brackets[-1].upper is None
    assert on.provincial_brackets[0].rate == Decimal("0.0505")
    assert on.provincial_bpa == Decimal("12989")
    assert on.provincial["surtax_rate_1"] == Decimal("0.2")
    assert on.bpaf_max == Decimal("16452") and on.canada_employment_amount == Decimal("1501")
    assert [c.code for c in on.federal_claim_codes] == [0, 1]
    assert [c.code for c in on.provincial_claim_codes] == [0, 1]


def test_every_figure_is_a_decimal(edition: PayrollEdition) -> None:
    constants = PayrollConstants.from_edition(edition, "BC")

    def walk(value: object) -> None:
        if dataclasses.is_dataclass(value):
            for f in dataclasses.fields(value):
                walk(getattr(value, f.name))
        elif isinstance(value, tuple):
            for item in value:
                walk(item)
        elif isinstance(value, float):
            raise AssertionError("float in PayrollConstants")

    walk(constants)
    assert all(isinstance(v, Decimal) for v in constants.provincial.values())


def test_quebec_uses_qpp_quebec_ei_and_qpip(edition: PayrollEdition) -> None:
    qc = PayrollConstants.from_edition(edition, "QC")
    assert qc.quebec and qc.pension.plan == "QPP"
    assert qc.pension.rate == Decimal("0.063")
    assert qc.pension.max_contribution == Decimal("4479.30")
    assert qc.ei.rate == Decimal("0.013") and qc.ei.max_premium == Decimal("895.70")
    assert qc.qpip is not None and qc.qpip.max_insurable == Decimal("103000")
    assert qc.qpip.employee_rate == Decimal("0.0043")
    assert qc.provincial_claim_codes == ()  # none seeded for Quebec


def test_frozen(edition: PayrollEdition) -> None:
    constants = PayrollConstants.from_edition(edition, "ON")
    with pytest.raises(dataclasses.FrozenInstanceError):
        constants.tax_year = 2027  # type: ignore[misc]
    with pytest.raises(TypeError):
        constants.provincial["bpa"] = Decimal(1)  # type: ignore[index]


def test_only_provinces_and_territories(edition: PayrollEdition) -> None:
    with pytest.raises(PayrollError) as caught:
        PayrollConstants.from_edition(edition, "FED")
    assert caught.value.error_dict["province"][0].code == "payroll.constants.province"


def test_json_form(edition: PayrollEdition) -> None:
    data = PayrollConstants.from_edition(edition, "ON").as_dict()
    assert data["edition"]["name"] == "T4127 January 2026"
    assert data["pension"]["ympe"] == "74600"
    assert data["pension"]["max_contribution"] == "4230.45"
    assert data["ei"]["rate"] == "0.0163"
    assert data["federal"]["brackets"][0] == {
        "lower": "0",
        "upper": "58523",
        "rate": "0.14",
        "constant": "0",
    }
    assert data["qpip"] is None

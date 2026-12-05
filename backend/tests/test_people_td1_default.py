"""M-04-T06 — default TD1 (basic personal amount of the edition) applied and flagged "TD1 missing"
when a form is absent; the seam the N-02 pre-flight (N-02-T06) and the N-04 engine call.

Acceptance: the pre-flight shows the warning (N-02). The pay-run pre-flight is built in parallel
(N-02-T06): ``pre_flight`` below stands in for it, calling the seam exactly as it will
(``numo9.people.td1.missing_td1(workers, pay_date)``).

Also: ``claim_for`` — both forms defaulted to the federal BPAF / provincial BPA (code 1) and
flagged; a form on file replaces its default only; the form in force on the pay date (mid-year
form, future-dated form); a move to Quebec asks for the TP-1015.3; exempt → E; additional tax and
prescribed zone from the federal form; contractors need no TD1; ``has_td1`` works without tables,
``claim_for`` refuses without them.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache

from numo9.accounts.models import User
from numo9.payroll.activation import activate_edition
from numo9.payroll.constants import clear_cache as clear_constants
from numo9.payroll.editions import upload_edition
from numo9.payroll.models import PayrollError
from numo9.people import td1
from numo9.people.models import Worker
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_helpers import payload_bytes, sample_payload
from tests.people_helpers import worker
from tests.test_people_td1_claim_codes import federal_table, ontario_table

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
PAY = D(2026, 3, 13)


@pytest.fixture(autouse=True)
def _edition() -> None:
    cache.clear()
    clear_constants()
    td1.clear_cache()
    payload = sample_payload()
    payload["claim_codes"] = federal_table() + ontario_table()
    for row in payload["provincial_constants"]:
        if row["jurisdiction"] == "ON":
            row["value"] = "12989"
    edition = upload_edition(payload_bytes(payload), "e.json").edition
    assert edition is not None
    activate_edition(edition)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def dana() -> User:
    return User.objects.create_user(email="dana@mapleandpine.ca", password="x" * 12, name="Dana")


def pre_flight(workers: list[Worker], pay_date: dt.date) -> list[dict[str, Any]]:
    """What the N-02-T06 pre-flight does with the seam: one warning row per worker."""
    return [
        {"level": "warning", "code": w.code, "worker": w.worker.pk, "message": w.message}
        for w in td1.missing_td1(workers, pay_date)
    ]


def test_pre_flight_shows_td1_missing(org: Organisation, dana: User) -> None:
    maya = worker(org)
    luc = worker(org, legal_first_name="Luc", legal_last_name="Tremblay", email="luc@ex.ca")
    with org_context(org):
        td1.capture(maya, "FED", 2026, "16452", user=dana)
        td1.capture(maya, "ON", 2026, "12989", user=dana)
        td1.capture(luc, "FED", 2026, "16452", user=dana)
        assert pre_flight([maya, luc], PAY) == [
            {
                "level": "warning",
                "code": "people.td1.missing",
                "worker": luc.pk,
                "message": "Luc Tremblay has no 2026 TD1ON. The basic personal amount is used "
                "until one is entered.",
            }
        ]
        nobody = worker(org, legal_first_name="Ana", legal_last_name="Silva", email="ana@ex.ca")
        [warning] = td1.missing_td1([nobody], PAY)
        assert warning.forms == ("TD1", "TD1ON") and warning.tax_year == 2026
        assert warning.message.startswith("Ana Silva has no 2026 TD1 or TD1ON.")
        assert (td1.has_td1(maya, PAY), td1.has_td1(luc, PAY)) == (True, False)


def test_default_basic_personal_amount_and_flag(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        found = td1.claim_for(maya, PAY)
        assert found.td1_missing and found.missing == ("TD1", "TD1ON")
        assert (found.federal.code, found.federal.tc, found.federal.defaulted) == (
            "1",
            M(16452),
            True,
        )
        assert (found.provincial.code, found.provincial.tc) == ("1", M(12989))
        assert found.province == "ON" and found.additional_tax == 0 and found.tax_year == 2026
        assert found.edition_name == "Test edition 2026-01-01"

        td1.capture(
            maya, "FED", 2026, "20000", user=dana, additional_tax=M(25), prescribed_zone=True
        )
        found = td1.claim_for(maya, PAY)
        assert found.missing == ("TD1ON",)
        assert (found.federal.code, found.federal.defaulted) == ("3", False)
        assert found.federal.claim is not None and found.additional_tax == M(25)
        assert found.prescribed_zone

        td1.capture(maya, "ON", 2026, "12989", user=dana, exempt=True)
        found = td1.claim_for(maya, PAY)
        assert not found.td1_missing and found.provincial.code == "E"


def test_form_in_force_on_the_pay_date(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        td1.capture(maya, "FED", 2026, "16452", user=dana, effective_from=D(2026, 3, 1))
        td1.capture(maya, "ON", 2026, "12989", user=dana)
        assert td1.claim_for(maya, D(2026, 2, 13)).missing == ("TD1",)  # future-dated form
        assert td1.claim_for(maya, PAY).missing == ()
        td1.capture(
            maya, "FED", 2026, "0", user=dana, effective_from=D(2026, 7, 1), multiple_employers=True
        )
        assert td1.claim_for(maya, D(2026, 6, 26)).federal.code == "1"
        assert td1.claim_for(maya, D(2026, 7, 10)).federal.code == "0"


def test_move_to_quebec_asks_for_the_tp_1015_3(org: Organisation, dana: User) -> None:
    luc = worker(org, legal_first_name="Luc", email="luc@ex.ca")
    with org_context(org):
        td1.capture(luc, "FED", 2026, "16452", user=dana)
        td1.capture(luc, "ON", 2026, "12989", user=dana)
        change_province(luc, "QC", D(2026, 6, 1), today=D(2026, 6, 1))
        assert td1.forms_missing(luc, D(2026, 5, 29)) == ()
        found = td1.claim_for(luc, D(2026, 6, 12))
        assert found.province == "QC" and found.missing == ("TP-1015.3",)
        # No Quebec claim-code table: the default amount itself is used.
        assert (found.provincial.code, found.provincial.tc) == ("X", M(12000))


def test_contractor_needs_no_td1_and_tables_needed_only_for_amounts(org: Organisation) -> None:
    ravi = worker(org, legal_first_name="Ravi", email="ravi@ex.ca", type="contractor")
    maya = worker(org)
    with org_context(org):
        assert td1.has_td1(ravi, PAY) and td1.missing_td1([ravi], PAY) == []
        later = D(2027, 1, 15)  # no 2027 edition loaded
        assert td1.forms_missing(maya, later) == ("TD1", "TD1ON")
        with pytest.raises(PayrollError):
            td1.claim_for(maya, later)

"""N-09-T02 — ``ROE`` model + reason code table (seeded).

Acceptance: migration, seeds. Also: the reference tables hold the documented data (30 reason codes,
7 pay-period rules, 30 block 17A/17C/19 codes) and the seed is idempotent; names follow the
language; an ROE starts as a draft with its blocks, is due 5 days after the final pay period;
status machine (draft ⇄ ready → submitted → amended) refuses illegal moves; a submitted ROE needs
a serial (W/M + 8 digits) and is frozen; recall "Y" needs a date and is refused for quits /
retirements / dismissals; dates in order; an amendment is for the same worker; 15C pay periods
1–53, once each; block 17/19 lines check their codes; audited; organisation-scoped (RLS).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.roe.models import (
    ROE,
    RoeError,
    ROEMoneyCode,
    ROEPayment,
    ROEPayPeriodEarning,
    ROEPayPeriodRule,
    ROEReasonCode,
    ROEStatus,
)
from numo9.roe.seed import seed_reference
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db

D = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def reason(code: str) -> ROEReasonCode:
    return ROEReasonCode.objects.get(code=code)


def make_roe(org: Organisation, **fields: Any) -> ROE:
    values: dict[str, Any] = {
        "worker": fields.pop("worker", None) or worker(org),
        "pay_period_type": "B",
        "first_day_worked": D(2026, 1, 5),
        "last_day_paid": D(2026, 11, 13),
        "final_pay_period_end": D(2026, 11, 20),
        "reason": reason("A00"),
        **fields,
    }
    with org_context(org):
        row = ROE(organisation=org, **values)
        row.save()
        return row


def code(error: RoeError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


# ---- reference data ----------------------------------------------------------------------------


def test_reason_codes_are_seeded() -> None:
    assert ROEReasonCode.objects.count() == 30
    a00 = reason("A00")
    assert a00.name_en == "Shortage of work / end of contract or season"
    assert a00.group == "A" and a00.recall_allowed and not a00.needs_comment
    assert reason("E00").name_en == "Quit" and not reason("E00").recall_allowed
    assert reason("M00").name_en == "Dismissal or suspension"
    assert not reason("G07").recall_allowed and reason("G07").note
    assert reason("K00").needs_comment
    groups = set(ROEReasonCode.objects.values_list("group", flat=True))
    assert groups == set("ABDEFGHJKMNPZ")


def test_pay_period_rules_and_money_codes_are_seeded() -> None:
    rules = {r.code: r for r in ROEPayPeriodRule.objects.all()}
    assert set(rules) == {"W", "B", "S", "E", "M", "O", "H"}
    biweekly = rules["B"]
    assert (biweekly.periods_per_year, biweekly.hours_periods) == (26, 27)
    assert (biweekly.earnings_periods, biweekly.total_earnings_periods) == (27, 14)
    assert (rules["W"].hours_periods, rules["M"].total_earnings_periods) == (53, 7)
    blocks = {
        block: set(ROEMoneyCode.objects.filter(block=block).values_list("code", flat=True))
        for block in ("17A", "17C", "19")
    }
    assert blocks["17A"] == {"1", "2", "3", "4"}
    assert {"E00", "Y00", "R00", "B05", "U15"} <= blocks["17C"]
    assert blocks["19"] == {"PSL01", "WLI01", "WLI02", "MAT01"}


def test_seed_is_idempotent_and_updates_names() -> None:
    ROEReasonCode.objects.filter(code="A00").update(name_en="old")
    assert seed_reference() == 0
    assert reason("A00").name_en == "Shortage of work / end of contract or season"
    assert ROEReasonCode.objects.count() == 30


def test_names_follow_the_language() -> None:
    with translation.override("fr-ca"):
        assert reason("E00").name == "Départ volontaire"
        assert str(reason("A00")).startswith("A00 Manque de travail")
    with translation.override("en-ca"):
        assert reason("E00").name == "Quit"


def test_reason_code_format_is_checked_by_the_database() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        ROEReasonCode.objects.create(code="A0", group="A", name_en="x", name_fr="y")


# ---- the ROE ----------------------------------------------------------------------------------


def test_new_roe_is_a_draft_due_five_days_after_the_final_pay_period(org: Organisation) -> None:
    roe = make_roe(org, occupation="Warehouse associate", insurable_hours=Decimal("975.00"))
    assert roe.status == ROEStatus.DRAFT
    assert roe.due_on == D(2026, 11, 25)
    assert roe.recall_code == "U" and roe.language == "E"
    with org_context(org):
        assert ROE.objects.get().worker.legal_last_name == "Chen"
    event = AuditEvent._base_manager.get(organisation=org, action="roe.roe.created")
    assert event.changes["occupation"][1] == "Warehouse associate"


def test_status_machine(org: Organisation) -> None:
    roe = make_roe(org)
    with org_context(org):
        with pytest.raises(RoeError) as caught:
            roe.transition(ROEStatus.SUBMITTED)
        assert code(caught.value) == "roe.transition"
        roe.transition(ROEStatus.READY)
        roe.save()
        roe.transition(ROEStatus.DRAFT)
        roe.save()
        roe.transition(ROEStatus.READY)
        roe.save()
        roe.status = ROEStatus.AMENDED  # assigned directly: still refused on save
        with pytest.raises(RoeError) as caught:
            roe.save()
        assert code(caught.value) == "roe.transition"


def test_new_roe_must_start_as_a_draft(org: Organisation) -> None:
    with pytest.raises(RoeError) as caught:
        make_roe(org, status=ROEStatus.READY)
    assert code(caught.value) == "roe.transition"


def test_submitted_roe_needs_a_serial_and_is_frozen(org: Organisation) -> None:
    roe = make_roe(org)
    with org_context(org):
        roe.transition(ROEStatus.READY)
        roe.save()
        roe.serial_number = "12345678"
        with pytest.raises(RoeError) as caught:
            roe.save()
        assert code(caught.value) == "roe.serial"
        roe.serial_number = ""
        roe.transition(ROEStatus.SUBMITTED)
        with pytest.raises(IntegrityError), transaction.atomic():
            roe.save()  # roe_filed_has_serial
        roe.serial_number = "W12345678"
        roe.save()
        roe.comments = "Changed after filing"
        with pytest.raises(RoeError) as caught:
            roe.save()
        assert code(caught.value) == "roe.filed"


def test_amended_roe_for_the_same_worker(org: Organisation) -> None:
    person = worker(org)
    first = make_roe(org, worker=person)
    with org_context(org):
        first.transition(ROEStatus.READY)
        first.serial_number = "W00000001"
        first.save()
        first.transition(ROEStatus.SUBMITTED)
        first.save()
    amendment = make_roe(org, worker=person, amends=first, comments="Corrected 15B")
    with org_context(org):
        assert first.amendments.get() == amendment
        first.transition(ROEStatus.AMENDED)
        first.save()
    other = worker(org, legal_first_name="Omar", email="omar@mapleandpine.ca")
    with pytest.raises(RoeError) as caught:
        make_roe(org, worker=other, amends=first)
    assert code(caught.value) == "roe.amends"


def test_recall_rules(org: Organisation) -> None:
    with pytest.raises(RoeError) as caught:
        make_roe(org, reason=reason("E00"), recall_code="Y", recall_date=D(2027, 1, 4))
    assert code(caught.value) == "roe.recall_reason"
    layoff = make_roe(org, recall_code="Y", recall_date=D(2027, 1, 4))
    assert layoff.recall_date == D(2027, 1, 4)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_roe(org, recall_code="Y")  # no date
    with pytest.raises(IntegrityError), transaction.atomic():
        make_roe(org, recall_code="N", recall_date=D(2027, 1, 4))


def test_dates_must_be_in_order(org: Organisation) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_roe(org, last_day_paid=D(2026, 11, 21))  # after the final pay period end


def test_pay_period_earnings_block_15c(org: Organisation) -> None:
    roe = make_roe(org)
    with org_context(org):
        for number in (1, 2, 27):
            ROEPayPeriodEarning.objects.create(
                organisation=org, roe=roe, period_number=number, amount=Decimal("2150.00")
            )
        assert list(roe.pay_periods.values_list("period_number", flat=True)) == [1, 2, 27]
        with pytest.raises(IntegrityError), transaction.atomic():
            ROEPayPeriodEarning.objects.create(
                organisation=org, roe=roe, period_number=1, amount=Decimal("1")
            )
        with pytest.raises(IntegrityError), transaction.atomic():
            ROEPayPeriodEarning.objects.create(
                organisation=org, roe=roe, period_number=54, amount=Decimal("1")
            )


def test_payments_blocks_17_and_19(org: Organisation) -> None:
    roe = make_roe(org)
    with org_context(org):
        vacation = ROEPayment.objects.create(
            organisation=org, roe=roe, block="17A", code="2", amount=Decimal("1032.50")
        )
        holiday = ROEPayment.objects.create(
            organisation=org,
            roe=roe,
            block="17B",
            start_date=D(2026, 12, 25),
            amount=Decimal("172"),
        )
        notice = ROEPayment.objects.create(
            organisation=org, roe=roe, block="17C", code="Y00", amount=Decimal("4300")
        )
        assert {p.block for p in roe.payments.all()} == {"17A", "17B", "17C"}
        assert (vacation.code, holiday.start_date, notice.code) == ("2", D(2026, 12, 25), "Y00")
        with pytest.raises(RoeError) as caught:
            ROEPayment.objects.create(
                organisation=org, roe=roe, block="17C", code="ZZZ", amount=Decimal("1")
            )
        assert code(caught.value) == "roe.payment_code"
        with pytest.raises(RoeError) as caught:
            ROEPayment.objects.create(
                organisation=org, roe=roe, block="19", code="PSL01", amount=Decimal("120")
            )
        assert code(caught.value) == "roe.payment_period"
        ROEPayment.objects.create(
            organisation=org,
            roe=roe,
            block="19",
            code="PSL01",
            start_date=D(2026, 11, 23),
            amount=Decimal("120"),
            period="day",
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            ROEPayment.objects.create(organisation=org, roe=roe, block="17B", amount=Decimal("1"))


def test_roes_are_organisation_scoped(org: Organisation) -> None:
    make_roe(org)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert ROE.objects.count() == 0
    with org_context(org):
        assert ROE.objects.count() == 1
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname FROM pg_class WHERE relrowsecurity AND relname LIKE 'roe_%%' "
            "ORDER BY relname"
        )
        assert [r[0] for r in cursor.fetchall()] == [
            "roe_roe",
            "roe_roepayment",
            "roe_roepayperiodearning",
            "roe_roereminder",  # N-09-T07
        ]

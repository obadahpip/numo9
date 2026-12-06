"""N-08-T03 — ``SlipYear``, ``Slip`` (type, box values JSON, status original / amended /
cancelled) and ``SlipSummary`` models.

Acceptance: the migration (yearend 0001) creates the three tables with row-level security. Also:
due date, the slip-year status machine, one slip year per tax year, box catalogue validation
(unknown / negative / non-amount / float), zero-amount slips refused, one holder, a T4 needs a
province, amended / cancelled need the replaced slip and a reason, one current slip per holder
and province, one current Summary per type, audit events, organisation scoping.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.yearend import boxes
from numo9.yearend.models import (
    ReportType,
    Slip,
    SlipSummary,
    SlipType,
    SlipYear,
    SlipYearStatus,
    YearendError,
    due_date,
)
from tests.people_helpers import worker
from tests.yearend_helpers import employer, slip, slip_year

pytestmark = pytest.mark.django_db


def code(error: YearendError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


@pytest.fixture
def org() -> Organisation:
    return employer()


def test_due_date_is_last_day_of_february_moved_past_weekends() -> None:
    assert due_date(2026) == dt.date(2027, 3, 1)  # Feb 28, 2027 is a Sunday
    assert due_date(2027) == dt.date(2028, 2, 29)  # leap year, a Tuesday
    assert due_date(2024) == dt.date(2025, 2, 28)  # a Friday
    assert due_date(2025) == dt.date(2026, 3, 2)  # Feb 28, 2026 is a Saturday


def test_slip_year_status_machine(org: Organisation) -> None:
    year = slip_year(org)
    assert year.status == SlipYearStatus.OPEN and year.due_date == dt.date(2027, 3, 1)
    with org_context(org):
        with pytest.raises(YearendError) as error:
            year.transition(SlipYearStatus.GENERATED)
        assert code(error.value) == "yearend.slip_year.transition"
        year.transition(SlipYearStatus.REVIEWED)
        assert year.reviewed_at is not None
        year.transition(SlipYearStatus.OPEN)
        year.transition(SlipYearStatus.REVIEWED)
        year.transition(SlipYearStatus.GENERATED)
        assert year.generated_at is not None
        with pytest.raises(YearendError):
            year.transition(SlipYearStatus.OPEN)
        year.transition(SlipYearStatus.AMENDED)
        year.transition(SlipYearStatus.AMENDED)
        year.refresh_from_db()
        assert year.status == SlipYearStatus.AMENDED
        actions = list(
            AuditEvent.objects.unscoped(reason="test")
            .filter(object_type="yearend.SlipYear", object_id=str(year.public_id))
            .values_list("action", flat=True)
        )
    assert "yearend.slipyear.created" in actions and len(actions) >= 6


def test_one_slip_year_per_tax_year(org: Organisation) -> None:
    slip_year(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        SlipYear.objects.create(organisation=org, tax_year=2026)
    with pytest.raises(YearendError) as error:
        slip_year(org, tax_year=2019)
    assert code(error.value) == "yearend.slip_year.tax_year"
    other = employer("Other Co.")
    assert slip_year(other).tax_year == 2026  # per organisation


def test_t4_slip_boxes_are_normalised_and_ordered(org: Organisation) -> None:
    maya = worker(org)
    year = slip_year(org)
    row = slip(
        year,
        slip_type=SlipType.T4,
        worker=maya,
        province="ON",
        boxes={"22": "11402.11", "14": Decimal("68250"), "16a": "0", "16": "3852.63"},
        details={"employment_code": ""},
    )
    assert list(row.boxes) == ["14", "16", "16A", "22"]
    assert row.boxes["14"] == "68250.00" and row.boxes["16A"] == "0.00"
    assert row.amounts()["16"] == Decimal("3852.63")
    assert row.holder_key == f"worker:{maya.pk}"
    assert row.report_type_code == "O" and row.is_current


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"boxes": {"048": "10.00"}}, "yearend.slip.unknown_box"),
        ({"boxes": {"14": "-1.00"}}, "yearend.slip.negative"),
        ({"boxes": {"14": "abc"}}, "yearend.slip.amount"),
        ({"boxes": {"14": 1.5}}, "yearend.slip.amount"),
        ({"boxes": {"14": "0.00"}}, "yearend.slip.zero"),
        ({"boxes": ["14"]}, "yearend.slip.boxes"),
        ({"province": ""}, "yearend.slip.t4_holder"),
        ({"details": []}, "yearend.slip.details"),
    ],
)
def test_slip_validation(org: Organisation, fields: dict[str, object], expected: str) -> None:
    year = slip_year(org)
    values = {"slip_type": SlipType.T4, "worker": worker(org), "province": "ON"}
    values.update({"boxes": {"14": "100.00"}, **fields})
    with pytest.raises(YearendError) as error:
        slip(year, **values)
    assert code(error.value) == expected


def test_a_slip_has_exactly_one_holder(org: Organisation) -> None:
    from numo9.contacts.models import Contact

    year = slip_year(org)
    with org_context(org):
        supplier = Contact.objects.create(
            organisation=org, display_name="Lakeview Design", roles=["supplier"]
        )
    t4a = slip(year, slip_type=SlipType.T4A, contact=supplier, boxes={"048": "4500.00"})
    assert t4a.holder_key == f"contact:{supplier.pk}" and t4a.province == ""
    for holders in ({}, {"contact": supplier, "worker": worker(org, email="x@y.ca")}):
        with pytest.raises(YearendError) as error:
            slip(year, slip_type=SlipType.T4A, boxes={"048": "1.00"}, **holders)
        assert code(error.value) == "yearend.slip.holder"
    # T4A other-information codes are three digits; T5 boxes are T5's
    with org_context(org):
        second = Contact.objects.create(
            organisation=org, display_name="Northern Holdings", roles=["supplier"]
        )
    assert slip(year, slip_type=SlipType.T4A, contact=second, boxes={"028": "5.00"})
    assert boxes.known_box("t5", "24") and not boxes.known_box("t5", "048")


def test_amend_and_cancel_replace_the_current_slip(org: Organisation) -> None:
    maya = worker(org)
    year = slip_year(org)
    original = slip(year, slip_type=SlipType.T4, worker=maya, province="ON", boxes={"14": "1.00"})
    with pytest.raises(YearendError) as error:
        slip(
            year,
            slip_type=SlipType.T4,
            worker=maya,
            province="ON",
            boxes={"14": "2.00"},
            report_type=ReportType.AMENDED,
        )
    assert code(error.value) == "yearend.slip.replaces"
    with pytest.raises(YearendError) as error:
        slip(
            year,
            slip_type=SlipType.T4,
            worker=maya,
            province="ON",
            boxes={"14": "2.00"},
            report_type=ReportType.AMENDED,
            replaces=original,
        )
    assert code(error.value) == "yearend.slip.reason"
    # two current slips for the same holder and province are refused by the database
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        slip(
            year,
            slip_type=SlipType.T4,
            worker=maya,
            province="ON",
            boxes={"14": "2.00"},
            report_type=ReportType.AMENDED,
            replaces=original,
            reason="Retro pay",
        )
    with org_context(org):
        original.is_current = False
        original.save(update_fields=["is_current", "updated_at"])
    amended = slip(
        year,
        slip_type=SlipType.T4,
        worker=maya,
        province="ON",
        boxes={"14": "2.00"},
        report_type=ReportType.AMENDED,
        replaces=original,
        reason="Retro pay",
    )
    assert amended.report_type_code == "A" and original.replaced_by == amended
    with org_context(org):
        amended.is_current = False
        amended.save(update_fields=["is_current", "updated_at"])
    cancelled = slip(
        year,
        slip_type=SlipType.T4,
        worker=maya,
        province="ON",
        boxes={},
        report_type=ReportType.CANCELLED,
        replaces=amended,
        reason="Not an employee",
    )
    assert cancelled.report_type_code == "C"
    # a second province is another slip
    assert slip(year, slip_type=SlipType.T4, worker=maya, province="AB", boxes={"14": "5.00"})
    # an original can't point at a replaced slip (database check)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Slip.objects.filter(pk=cancelled.pk).update(report_type=ReportType.ORIGINAL)


def test_summary_one_current_per_type(org: Organisation) -> None:
    year = slip_year(org)
    with org_context(org):
        first = SlipSummary.objects.create(
            organisation=org,
            slip_year=year,
            slip_type=SlipType.T4A,
            slip_count=1,
            totals={"048": "4500.00"},
        )
        assert first.report_type_code == "O" and first.amounts() == {"048": Decimal("4500.00")}
        with pytest.raises(IntegrityError), transaction.atomic():
            SlipSummary.objects.create(organisation=org, slip_year=year, slip_type=SlipType.T4A)
        with pytest.raises(IntegrityError), transaction.atomic():
            SlipSummary.objects.create(
                organisation=org,
                slip_year=year,
                slip_type=SlipType.T5,
                report_type=ReportType.CANCELLED,
            )
        SlipSummary.objects.create(organisation=org, slip_year=year, slip_type=SlipType.T5)


def test_scoping_and_row_level_security(org: Organisation) -> None:
    slip_year(org)
    other = employer("Other Co.")
    with org_context(other):
        assert SlipYear.objects.count() == 0
    with connection.cursor() as cursor:
        for table in ("yearend_slipyear", "yearend_slip", "yearend_slipsummary"):
            cursor.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s",
                [table],
            )
            assert cursor.fetchone() == (True, True), table


def test_money_helper_refuses_floats_and_rounds_half_up() -> None:
    assert boxes.money("2.005") == Decimal("2.01")
    with pytest.raises(TypeError):
        boxes.money(2.5)
    with pytest.raises(ValueError):
        boxes.money("NaN")
    assert boxes.label("t4", "14") == "Employment income"
    assert boxes.label("t4", "40") == "Other information 40"

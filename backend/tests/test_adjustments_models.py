"""K-10-T02 — ``ProposedAdjustment`` (number, description, book, journal type, status
Draft/Posted/Discarded) and its lines.

Acceptance: the migration applies (the test database is migrated with it). Also: AJE-n labels,
numbers per organisation and never reused (a discarded number stays taken), the database checks
(status, book, journal type, posted needs its journal, amounts not negative, one line number per
adjustment), totals, and row-level isolation between organisations.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.adjustments.models import (
    AdjustmentStatus,
    AdjustmentType,
    ProposedAdjustment,
    ProposedAdjustmentLine,
)
from numo9.ledger.models import JournalCategory
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.adjustment_helpers import YEAR_END, chart, make_adjustment

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Refined Interiors Inc.")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def accounts(org: Organisation) -> dict[str, Any]:
    return chart(org)


def test_migration_applied_tables_exist() -> None:
    tables = connection.introspection.table_names()
    assert "adjustments_proposedadjustment" in tables
    assert "adjustments_proposedadjustmentline" in tables


def test_defaults_label_and_totals(org: Organisation, accounts: dict[str, Any]) -> None:
    item = make_adjustment(
        org, [(accounts["prepaid"], "120.00", ""), (accounts["fees"], "", "120.00")]
    )
    item.refresh_from_db()
    assert item.label == "AJE-1" and str(item) == "AJE-1"
    assert item.status == AdjustmentStatus.DRAFT and item.is_draft
    assert item.book == "both" and item.journal_type == AdjustmentType.ADJUSTING
    assert item.date == YEAR_END
    assert item.totals() == (D("120.00"), D("120.00"))
    assert [line.line_no for line in item.lines.all()] == [1, 2]


def test_types_are_the_c03_journal_types() -> None:
    assert set(AdjustmentType.values) == {
        JournalCategory.ADJUSTING,
        JournalCategory.RECLASS,
        JournalCategory.TAX_ADJUSTMENT,
    }


def test_numbers_per_organisation_never_reused(org: Organisation, accounts: dict[str, Any]) -> None:
    first = make_adjustment(org, [])
    second = make_adjustment(org, [])
    second.status = AdjustmentStatus.DISCARDED
    second.save()
    third = make_adjustment(org, [])
    assert [first.number, second.number, third.number] == [1, 2, 3]
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert ProposedAdjustment.next_number(other) == 1


def test_number_unique_per_organisation(org: Organisation) -> None:
    make_adjustment(org, [])
    with pytest.raises(IntegrityError), transaction.atomic():
        ProposedAdjustment.objects.create(organisation=org, number=1, date=YEAR_END)


@pytest.mark.parametrize(
    ("field", "value"),
    [("status", "approved"), ("book", "neither"), ("journal_type", "general")],
)
def test_choice_checks(org: Organisation, field: str, value: str) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        ProposedAdjustment.objects.create(
            organisation=org, number=9, date=YEAR_END, **{field: value}
        )


def test_posted_needs_its_journal(org: Organisation) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        ProposedAdjustment.objects.create(
            organisation=org, number=9, date=YEAR_END, status=AdjustmentStatus.POSTED
        )


def test_line_checks(org: Organisation, accounts: dict[str, Any]) -> None:
    item = make_adjustment(org, [(accounts["prepaid"], "1.00", "")])
    with pytest.raises(IntegrityError), transaction.atomic():
        ProposedAdjustmentLine.objects.create(
            organisation=org, adjustment=item, line_no=2, account=accounts["fees"], debit=D("-1")
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        ProposedAdjustmentLine.objects.create(
            organisation=org, adjustment=item, line_no=1, account=accounts["fees"], credit=D("1")
        )


def test_other_organisation_never_sees_them(org: Organisation, accounts: dict[str, Any]) -> None:
    make_adjustment(org, [(accounts["prepaid"], "1.00", "")])
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert ProposedAdjustment.objects.count() == 0
        assert ProposedAdjustmentLine.objects.count() == 0
    assert ProposedAdjustment.objects.count() == 1


def test_created_and_updated_are_audited(org: Organisation) -> None:
    from numo9.audit.models import AuditEvent

    item = make_adjustment(org, [], description="Accrue fees")
    item.description = "Accrue bank fees"
    item.save()
    actions = list(
        AuditEvent.objects.filter(action__startswith="adjustments.").values_list(
            "action", flat=True
        )
    )
    assert "adjustments.proposedadjustment.created" in actions
    assert "adjustments.proposedadjustment.updated" in actions

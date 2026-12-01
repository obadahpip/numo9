"""H-04-T03 — stock adjustment and transfer documents: drafts with lines, base quantities from
the item's units (2 box of 12 → 24 ea), the database rules (a posted document has a number and a
posting time, numbers unique, a transfer between two different locations, positive transfer
quantities, no negative unit cost)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.inventory.models import (
    InventoryError,
    StockAdjustment,
    StockAdjustmentLine,
    StockDocumentStatus,
    StockTransfer,
    StockTransferLine,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.inventory_helpers import box_of, location, tracked_item

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    screws = tracked_item(org, "SC-12", name="Wood screws")
    return {
        "org": org,
        "chair": tracked_item(org),
        "screws": screws,
        "box": box_of(org, screws),
        "main": location(org, "MAIN", "Main Warehouse"),
        "store": location(org, "MTL", "Montréal Store"),
    }


def test_adjustment_draft_with_lines_and_base_quantities(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        adjustment = StockAdjustment(organisation=org, date=DAY, location=books["main"])
        adjustment.save()
        StockAdjustmentLine(
            organisation=org, adjustment=adjustment, item=books["chair"], quantity=Decimal("-2")
        ).save()
        StockAdjustmentLine(
            organisation=org,
            adjustment=adjustment,
            item=books["screws"],
            entered_unit=books["box"],
            quantity=Decimal("2"),
            unit_cost=Decimal("0.25"),
            position=1,
        ).save()
        lines = list(adjustment.lines.all())
    assert adjustment.status == StockDocumentStatus.DRAFT and adjustment.number == ""
    assert [(line.base_qty, getattr(line.entered_unit, "code", None)) for line in lines] == [
        (Decimal("-2"), "ea"),
        (Decimal("24"), "box"),
    ]


def test_a_unit_without_conversion_is_refused(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        transfer = StockTransfer(
            organisation=org, date=DAY, from_location=books["main"], to_location=books["store"]
        )
        transfer.save()
        line = StockTransferLine(
            organisation=org,
            transfer=transfer,
            item=books["chair"],
            entered_unit=books["box"],
            quantity=Decimal("1"),
        )
        with pytest.raises(InventoryError) as caught:
            line.save()
    assert "entered_unit" in caught.value.error_dict


def test_transfer_rules_at_the_database(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        with pytest.raises(IntegrityError), transaction.atomic():
            StockTransfer(
                organisation=org, date=DAY, from_location=books["main"], to_location=books["main"]
            ).save()
        transfer = StockTransfer(
            organisation=org, date=DAY, from_location=books["main"], to_location=books["store"]
        )
        transfer.save()
        with pytest.raises(IntegrityError), transaction.atomic():
            StockTransferLine(
                organisation=org, transfer=transfer, item=books["chair"], quantity=Decimal("-1")
            ).save()


def test_posted_documents_are_numbered_and_numbers_unique(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        with pytest.raises(IntegrityError), transaction.atomic():
            StockAdjustment(
                organisation=org,
                date=DAY,
                location=books["main"],
                status=StockDocumentStatus.POSTED,
            ).save()
        StockAdjustment(
            organisation=org,
            date=DAY,
            location=books["main"],
            status=StockDocumentStatus.POSTED,
            number="ADJ-0001",
            posted_at=timezone.now(),
        ).save()
        with pytest.raises(IntegrityError), transaction.atomic():
            StockAdjustment(
                organisation=org,
                date=DAY,
                location=books["main"],
                status=StockDocumentStatus.POSTED,
                number="ADJ-0001",
                posted_at=timezone.now(),
            ).save()
        adjustment = StockAdjustment(organisation=org, date=DAY, location=books["main"])
        adjustment.save()
        with pytest.raises(IntegrityError), transaction.atomic():
            StockAdjustmentLine(
                organisation=org,
                adjustment=adjustment,
                item=books["chair"],
                quantity=Decimal("1"),
                unit_cost=Decimal("-1"),
            ).save()

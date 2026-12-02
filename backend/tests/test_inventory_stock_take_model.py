"""H-07-T09 — ``StockTake`` (location, status draft / counting / submitted / approved /
cancelled, blind, snapshot times, count adjustment) and ``StockTakeLine`` (item, batch / serial,
snapshot, counted, moved, expected, variance).

Acceptance: the migration applies (row-level security on both tables); a stock take starts as a
blind draft; a started one has its number and start time (database check), numbers are unique per
organisation; one line per item × batch × serial — an empty batch / serial counts as a value; a
counted quantity is never negative; a line names a batch or a serial, not both; the separate
approver setting defaults to on; stock takes are audited."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.inventory.fefo import tracking_settings
from numo9.inventory.models import Batch, SerialNumber, StockTake, StockTakeLine
from numo9.tenancy.context import org_context
from tests.tracking_helpers import tracking_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return tracking_books()


def take(books: dict[str, Any], **fields: Any) -> StockTake:
    with org_context(books["org"]):
        made = StockTake(organisation=books["org"], location=books["main"], **fields)
        made.save()
        return made


def line(books: dict[str, Any], st: StockTake, item: str, **fields: Any) -> StockTakeLine:
    with org_context(books["org"]):
        made = StockTakeLine(organisation=books["org"], stock_take=st, item=books[item], **fields)
        made.save()
        return made


@pytest.mark.parametrize("table", ["inventory_stocktake", "inventory_stocktakeline"])
def test_tables_have_row_level_security(table: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = %s", [table])
        assert cursor.fetchone() == (True,)


def test_new_stock_take_is_a_blind_draft_and_started_ones_are_numbered(
    books: dict[str, Any],
) -> None:
    draft = take(books)
    assert (draft.status, draft.blind, draft.number, draft.is_open) == ("draft", True, "", True)
    assert str(draft) == "Draft stock take"
    with transaction.atomic(), pytest.raises(IntegrityError):
        take(books, status="counting")  # no number / start time
    first = take(books, status="counting", number="ST-0001", started_at=timezone.now())
    with transaction.atomic(), pytest.raises(IntegrityError):
        take(books, status="counting", number="ST-0001", started_at=timezone.now())
    with transaction.atomic(), pytest.raises(IntegrityError):
        StockTake._base_manager.filter(pk=first.pk).update(status="approved")  # not dated
    with transaction.atomic(), pytest.raises(IntegrityError):
        StockTake._base_manager.filter(pk=first.pk).update(status="lost")


def test_one_line_per_item_batch_and_serial(books: dict[str, Any]) -> None:
    st = take(books)
    line(books, st, "chair", snapshot_qty=D(14))
    with transaction.atomic(), pytest.raises(IntegrityError):
        line(books, st, "chair")  # empty batch / serial counts as a value
    with org_context(books["org"]):
        lot = Batch(organisation=books["org"], item=books["stain"], number="L-1")
        lot.save()
        unit = SerialNumber(
            organisation=books["org"], item=books["saw"], number="SN-1", location=books["main"]
        )
        unit.save()
    line(books, st, "stain", batch=lot)
    line(books, st, "saw", serial=unit, snapshot_qty=D(1))
    with transaction.atomic(), pytest.raises(IntegrityError):
        line(books, st, "stain", batch=lot)
    with transaction.atomic(), pytest.raises(IntegrityError):
        line(books, st, "saw", batch=lot, serial=unit)
    with transaction.atomic(), pytest.raises(IntegrityError):
        line(books, st, "stain", counted_qty=D(-1))


def test_separate_approver_defaults_on_and_changes_are_audited(books: dict[str, Any]) -> None:
    assert tracking_settings(books["org"]).stock_take_separate_approver is True
    st = take(books)
    with org_context(books["org"]):
        st.notes = "Year-end count"
        st.save()
        assert (
            AuditEvent.objects.filter(
                organisation=books["org"], object_type="inventory.StockTake"
            ).count()
            == 2
        )

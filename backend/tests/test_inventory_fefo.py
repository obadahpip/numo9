"""H-06-T07 — first-expiry-first-out batch suggestion and the expired-batch warn / block setting.

Acceptance: the suggestion picks the earliest expiry with stock at the location (expired batches
skipped, batches without stock or elsewhere ignored, no expiry date last), crossing batches when
one isn't enough, with the shortfall; a batch issue without picks follows it; issuing an expired
batch warns by default and is refused when the organisation blocks expired batches (transfers and
adjustments are never refused); the setting is audited."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.inventory.fefo import expired_policy, suggest, tracking_settings
from numo9.inventory.models import ExpiredPolicy, MovementType, TrackingSettings
from numo9.inventory.tracking import TrackingConflict
from numo9.tenancy.context import org_context
from tests.tracking_helpers import batches, level, record, tracking_books, transfer

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = tracking_books()
    record(
        books,
        "stain",
        "96",
        batches(
            ("L-2402", "70", "2026-09-01", "2027-03-01"),
            ("L-2311", "20", "2026-06-20", "2026-12-20"),
            ("L-2310", "6", "2026-05-30", "2026-11-30"),
        ),
        day=dt.date(2026, 11, 1),
    )
    record(books, "stain", "5", batches(("L-NOEXP", "5")), day=dt.date(2026, 11, 1))
    record(books, "stain", "9", batches(("L-STORE", "9", None, "2026-12-01")), where="store")
    return books


def block(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        TrackingSettings(organisation=books["org"], expired_policy=ExpiredPolicy.BLOCK).save()


def test_suggestion_picks_the_earliest_expiry_with_stock(books: dict[str, Any]) -> None:
    found = suggest(books["stain"], books["main"], D(30), dt.date(2026, 12, 2))
    assert [(s.batch.number, s.available, s.take, s.expiry_state) for s in found.rows] == [
        ("L-2311", D(20), D(20), "soon"),
        ("L-2402", D(70), D(10), "ok"),
        ("L-NOEXP", D(5), D(0), "ok"),
    ]
    assert found.shortfall == 0
    assert [s.batch.number for s in found.expired] == ["L-2310"]  # skipped
    short = suggest(books["stain"], books["main"], D(100), dt.date(2026, 12, 2))
    assert short.shortfall == D(5)


def test_issue_without_picks_follows_the_suggestion(books: dict[str, Any]) -> None:
    done = record(books, "stain", "-25", day=dt.date(2026, 12, 2))
    assert (level(books, "L-2311"), level(books, "L-2402"), level(books, "L-2310")) == (
        D(0),
        D(65),
        D(6),
    )
    assert done.warnings == []
    with pytest.raises(TrackingConflict) as short:
        record(books, "stain", "-80", day=dt.date(2026, 12, 2))
    assert short.value.error_list[0].code == "inventory.batch.insufficient"
    assert "only 70 in unexpired batches at MAIN, 80 needed" in str(short.value.messages[0])


def test_expired_batch_issue_warns_by_default(books: dict[str, Any]) -> None:
    assert expired_policy(books["org"]) == ExpiredPolicy.WARN
    done = record(books, "stain", "-2", batches(("L-2310", "2")), day=dt.date(2026, 12, 2))
    assert done.warnings == [
        {
            "code": "inventory.batch.expired",
            "detail": "Batch L-2310 of PT-500 expired on 2026-11-30.",
        }
    ]
    assert level(books, "L-2310") == D(4)
    # Not expired on the expiry date itself.
    on_the_day = record(books, "stain", "-1", batches(("L-2310", "1")), day=dt.date(2026, 11, 30))
    assert on_the_day.warnings == []


def test_expired_batch_issue_is_refused_when_blocked(books: dict[str, Any]) -> None:
    block(books)
    with pytest.raises(TrackingConflict) as refused:
        record(books, "stain", "-2", batches(("L-2310", "2")), day=dt.date(2026, 12, 2))
    assert refused.value.error_list[0].code == "inventory.batch.expired"
    assert "doesn't issue expired batches" in str(refused.value.messages[0])
    # Writing expired stock off and moving it stay possible.
    record(
        books,
        "stain",
        "-2",
        batches(("L-2310", "2")),
        kind=MovementType.ADJUSTMENT,
        day=dt.date(2026, 12, 2),
    )
    transfer(books, "stain", "4", batches(("L-2310", "4")), day=dt.date(2026, 12, 2))
    assert (level(books, "L-2310"), level(books, "L-2310", "store")) == (D(0), D(4))


def test_setting_defaults_and_is_audited(books: dict[str, Any]) -> None:
    assert tracking_settings(books["org"]).pk is None  # defaults until chosen
    block(books)
    assert expired_policy(books["org"]) == ExpiredPolicy.BLOCK
    with org_context(books["org"]):
        assert AuditEvent.objects.filter(action__startswith="inventory.trackingsettings").exists()

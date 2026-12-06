"""O-02-T02 — ``Engagement`` and ``EngagementLine`` models + migration (practice 0004).

Acceptance: the migration applies cleanly (rollback checked with ``migrate practice 0003`` on the
development database — see the commit). Also: numbers per practice; a line snapshots the service
and its price on the engagement date (a later price change leaves it alone); an override needs a
reason; archived services can't be put on a new engagement; only an organisation the practice
serves and the user may access; database rules.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement, total, usage_count
from numo9.practice.models import Engagement, EngagementLine, EngagementStatus
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db

D = dt.date


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: D(2026, 12, 6))
    return EngagementWorld()


def _codes(error: ValidationError) -> dict[str, str]:
    return {k: v[0].code or "" for k, v in error.error_dict.items()}


def test_the_migration_is_applied() -> None:
    executor = MigrationExecutor(connection)
    assert ("practice", "0004_engagements") in executor.loader.applied_migrations


def test_lines_snapshot_the_service_and_its_price_on_the_engagement_date(
    w: EngagementWorld,
) -> None:
    catalogue.schedule_price(w.year_end, "1900.00", D(2027, 1, 1))
    engagement = create_engagement(
        w.firm,
        w.maple,
        user=w.sam,
        lines=[LineInput(w.year_end), LineInput(w.bookkeeping, quantity="12")],
        period_start=D(2026, 1, 1),
        period_end=D(2026, 12, 31),
    )
    assert (engagement.number, engagement.status) == ("ENG-0001", EngagementStatus.PROPOSED)
    assert engagement.title == "T2 year-end package"
    lines = list(EngagementLine.objects.for_practice(w.firm).filter(engagement=engagement))
    assert [(x.description, x.unit_price, x.quantity) for x in lines] == [
        ("T2 year-end package", Decimal("1850.00"), Decimal("1.00")),
        ("Monthly bookkeeping", Decimal("350.00"), Decimal("12.00")),
    ]
    assert lines[0].tax_code == "sales.ON.standard" and lines[1].billing_type == "monthly"
    assert total(engagement) == Decimal("6050.00")
    # A later price change and a renamed service never touch the line.
    catalogue.update_service(w.year_end, name="Year-end package (T2)")
    lines[0].refresh_from_db()
    assert (lines[0].description, lines[0].unit_price) == (
        "T2 year-end package",
        Decimal("1850.00"),
    )
    later = create_engagement(
        w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)], engagement_date=D(2027, 1, 5)
    )
    assert later.number == "ENG-0002"
    assert EngagementLine.objects.for_practice(w.firm).get(engagement=later).unit_price == Decimal(
        "1900.00"
    )
    assert usage_count(w.year_end) == 2


def test_override_needs_a_reason(w: EngagementWorld) -> None:
    with pytest.raises(ValidationError) as refused:
        create_engagement(
            w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end, unit_price="1500")]
        )
    assert _codes(refused.value) == {"override_reason": "practice.engagement.override_reason"}
    engagement = create_engagement(
        w.firm,
        w.maple,
        user=w.sam,
        lines=[LineInput(w.year_end, unit_price="1500", override_reason="Loyal client discount")],
    )
    line = EngagementLine.objects.for_practice(w.firm).get(engagement=engagement)
    assert (line.unit_price, line.catalogue_price) == (Decimal("1500.00"), Decimal("1850.00"))


def test_archived_services_and_unassigned_organisations_are_refused(w: EngagementWorld) -> None:
    with pytest.raises(ValidationError) as refused:
        create_engagement(w.firm, w.erable, user=w.sam, lines=[LineInput(w.year_end)])
    assert _codes(refused.value) == {"organisation": "practice.engagement.not_served"}
    create_engagement(w.firm, w.erable, user=w.admin_user, lines=[LineInput(w.year_end)])  # admin
    catalogue.archive_service(w.bookkeeping)
    with pytest.raises(ValidationError) as archived:
        create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.bookkeeping)])
    assert archived.value.code == "practice.service.archived"


def _db_refuses(w: EngagementWorld, **fields: Any) -> None:
    values: dict[str, Any] = {
        "practice": w.firm,
        "organisation": w.maple,
        "number": "ENG-9999",
        "title": "X",
        "engagement_date": D(2026, 12, 6),
        **fields,
    }
    with transaction.atomic(), pytest.raises(IntegrityError):
        Engagement(**values).save()


def test_database_rules(w: EngagementWorld) -> None:
    _db_refuses(w, status="lost")
    _db_refuses(w, status=EngagementStatus.CANCELLED)  # without a reason
    _db_refuses(w, period_start=D(2026, 2, 1), period_end=D(2026, 1, 1))
    create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    _db_refuses(w, number="ENG-0001")

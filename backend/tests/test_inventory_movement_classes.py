"""H-10-T05 — classification Fast / Normal / Slow / Dead with the organisation's thresholds
(``AnalyticsSettings``, extended from H-09's ABC thresholds).

Acceptance: fixture classes correct — 30 days to Oct 31 with the defaults (dead 180 days without
a sale, slow cover > 180, fast cover ≤ 30): chair (cover 25.0) and lamp (24.0) Fast; desk (70 on
hand, 30 sold → cover 70.0) Normal; table at Main (never sold, 60 days of history) Slow — no
recent sales; rug (last sale Apr 1, 213 days) Dead; table at the store on back-order while selling
Fast. Changed thresholds re-classify; refusals name the field; the change is audited; the
database refuses an inconsistent row."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.inventory.analytics_abc import set_thresholds as set_abc
from numo9.inventory.analytics_abc import thresholds as abc
from numo9.inventory.analytics_classes import (
    Thresholds,
    apply,
    counts,
    set_thresholds,
    thresholds,
)
from numo9.inventory.analytics_models import AnalyticsSettings
from numo9.inventory.analytics_movement import MovementQuery, analyse
from numo9.inventory.models import InventoryError
from numo9.tenancy.context import org_context
from tests.movement_helpers import class_books

pytestmark = pytest.mark.django_db
OCT31 = dt.date(2026, 10, 31)


@pytest.fixture
def books() -> dict[str, Any]:
    return class_books()


def _classes(books: dict[str, Any]) -> dict[tuple[str, str], tuple[str, str]]:
    items = {books[k].pk: k for k in ("chair", "table", "lamp", "rug", "desk")}
    places = {books[k].pk: k for k in ("main", "store")}
    rows = apply(analyse(books["org"], MovementQuery(OCT31, 30)), books["org"], OCT31)
    return {(items[r.item_id], places[r.location_id]): (r.cls, r.reason) for r in rows}


def test_fixture_classes_with_the_default_thresholds(books: dict[str, Any]) -> None:
    assert thresholds(books["org"]) == Thresholds(180, 180, 30, 90, False)
    assert _classes(books) == {
        ("chair", "main"): ("fast", "fast.cover"),
        ("lamp", "store"): ("fast", "fast.cover"),
        ("desk", "main"): ("normal", "normal"),
        ("table", "main"): ("slow", "slow.no_sales"),
        ("rug", "main"): ("dead", "dead.idle"),
        ("table", "store"): ("fast", "fast.cover"),
    }


def test_the_organisations_thresholds_reclassify_and_are_audited(books: dict[str, Any]) -> None:
    org = books["org"]
    set_abc(org, abc(org)[0], abc(org)[1])  # the H-09 row exists first: one row for both
    changed = set_thresholds(org, Thresholds(60, 60, 20, 180, True), books["owner"])
    assert changed == Thresholds(60, 60, 20, 180, True)
    classes = _classes(books)
    assert classes[("table", "main")] == ("dead", "dead.idle")  # 60 days without a sale
    assert classes[("desk", "main")] == ("slow", "slow.cover")  # 70.0 > 60
    assert classes[("chair", "main")] == ("normal", "normal")  # 25.0 > 20
    with org_context(org):
        assert AnalyticsSettings.objects.count() == 1
        actions = list(
            AuditEvent.objects.filter(organisation=org, object_type="inventory.AnalyticsSettings")
            .order_by("created_at", "id")
            .values_list("action", flat=True)
        )
    assert actions == ["inventory.analyticssettings.created", "inventory.analyticssettings.updated"]
    rows = apply(analyse(org, MovementQuery(OCT31, 30)), org, OCT31)
    assert counts(rows) == {"fast": 1, "normal": 2, "slow": 1, "dead": 2}  # lamp 24.0 > 20 too


@pytest.mark.parametrize(
    ("values", "field"),
    [
        (Thresholds(0, 180, 30), "dead_days"),
        (Thresholds(180, 4000, 30), "slow_cover_days"),
        (Thresholds(180, 180, 180), "fast_cover_days"),
        (Thresholds(180, 180, 30, 45), "window"),
    ],
)
def test_refusals_name_the_field(books: dict[str, Any], values: Thresholds, field: str) -> None:
    with pytest.raises(InventoryError) as refused:
        set_thresholds(books["org"], values)
    assert list(refused.value.error_dict) == [field]
    assert thresholds(books["org"]) == Thresholds()


def test_the_database_refuses_fast_above_slow(books: dict[str, Any]) -> None:
    org = books["org"]
    set_thresholds(org, Thresholds())
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        AnalyticsSettings._base_manager.filter(organisation=org).update(fast_cover_days=500)

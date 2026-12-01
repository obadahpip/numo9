"""H-03-T13 — ``manage.py tieout_stocklevels``: every cached ``StockLevel.qty_on_hand`` equals
Σ movement ``base_qty`` of its item × location.

- the H-04 inventory fixture (receipts, invoice + revision, credit note, adjustment, transfer,
  reversal through the real services) shows 0 differences;
- a drifted cache (raw update) and a lost level row are each reported with the item, location and
  figures, and the command fails (exit 1);
- Hypothesis: any sequence of the H-04 operations (``tests.test_inventory_property``) leaves
  0 differences, and one unit of drift injected afterwards on any level is caught for exactly that
  item × location.
"""

from __future__ import annotations

import os
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import transaction
from django.db.models import F
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.inventory.fixtures import load_fixture
from numo9.inventory.models import StockLevel
from numo9.inventory.tieout import stocklevel_differences, stocklevel_tieout
from tests.test_inventory_property import OPS, apply, world  # noqa: F401 — fixture re-export

pytestmark = pytest.mark.django_db
SEQUENCES = int(os.environ.get("NUMO9_STOCKLEVEL_PROPERTY_EXAMPLES", "40"))


def test_fixture_has_zero_differences() -> None:
    org = load_fixture()
    rows = stocklevel_tieout(org)
    assert len(rows) >= 3  # chairs and tables at Main, the transfer's target…
    assert all(row.level is not None for row in rows)
    assert stocklevel_differences(org) == []


def test_command_passes_on_the_fixture() -> None:
    out = StringIO()
    call_command("tieout_stocklevels", "--load", stdout=out)
    assert "on hand = Σ movements" in out.getvalue()
    assert "FAIL" not in out.getvalue()


def test_injected_drift_fails_the_command() -> None:
    out = StringIO()
    with pytest.raises(CommandError, match="1 stock level"):
        call_command("tieout_stocklevels", "--inject-drift", stdout=out)
    assert "FAIL" in out.getvalue() and "difference 1" in out.getvalue()


def test_missing_level_row_is_reported() -> None:
    org = load_fixture()
    level = StockLevel._base_manager.filter(organisation_id=org.pk, qty_on_hand__gt=0).first()
    assert level is not None
    item_id, location_id, qty = level.item_id, level.location_id, level.qty_on_hand
    StockLevel._base_manager.filter(pk=level.pk).delete()
    [row] = stocklevel_differences(org)
    assert (row.item_id, row.location_id) == (item_id, location_id)
    assert row.level is None and row.movements == qty and row.difference == -qty
    out = StringIO()
    with pytest.raises(CommandError):
        call_command("tieout_stocklevels", "--org", str(org.public_id), stdout=out)
    assert "level missing" in out.getvalue()


def test_other_organisations_are_not_mixed_in() -> None:
    first, second = load_fixture(), load_fixture()
    level = StockLevel._base_manager.filter(organisation_id=second.pk).first()
    assert level is not None
    StockLevel._base_manager.filter(pk=level.pk).update(qty_on_hand=F("qty_on_hand") + 5)
    assert stocklevel_differences(first) == []
    assert len(stocklevel_differences(second)) == 1


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
    ],
)
@given(ops=st.lists(OPS, min_size=1, max_size=8), drift=st.integers(0, 50), pick=st.integers(0, 9))
def test_stock_levels_tie_out_after_any_sequence(
    world: dict[str, Any],  # noqa: F811 — the H-04 property fixture
    ops: list[tuple[Any, ...]],
    drift: int,
    pick: int,
) -> None:
    org = world["org"]
    with transaction.atomic():  # each example in its own savepoint, rolled back
        state: dict[str, list[Any]] = {"invoices": [], "documents": []}
        for op in ops:
            apply(world, state, op)
        assert stocklevel_differences(org) == []
        levels = list(StockLevel._base_manager.filter(organisation_id=org.pk).order_by("pk"))
        if levels and drift:
            target = levels[pick % len(levels)]
            StockLevel._base_manager.filter(pk=target.pk).update(
                qty_on_hand=F("qty_on_hand") + Decimal(drift)
            )
            [row] = stocklevel_differences(org)
            assert (row.item_id, row.location_id) == (target.item_id, target.location_id)
            assert row.difference == drift
        transaction.set_rollback(True)

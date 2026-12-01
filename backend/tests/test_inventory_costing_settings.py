"""H-05-T03 — CostingSettings and the change-guard (ADR-0011 §1).

Moving average, organisation-wide is the default; a change takes effect only on the first day of
a fiscal year, never on a date that already has movements nor in a locked period; the setting in
force on a date is the latest one started; every change is audited."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.inventory.costing_settings import change_costing, regime_on, regimes
from numo9.inventory.models import CostingMethod, CostingSettings, InventoryError, MovementType
from numo9.inventory.movements import MovementLine, MovementService
from numo9.orgsettings.models import LockDate, LockModule
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def test_default_is_moving_average_organisation_wide(books: dict[str, Any]) -> None:
    regime = regime_on(books["org"], dt.date(2026, 6, 1))
    assert (regime.method, regime.per_location, regime.start) == ("average", False, None)
    assert regime.scope(7, 3) == (7, None)


def test_mid_year_change_rejected_with_message(books: dict[str, Any]) -> None:
    with org_context(books["org"]), pytest.raises(InventoryError) as refused:
        change_costing(
            books["org"],
            method=CostingMethod.FIFO,
            per_location=False,
            effective_from=dt.date(2027, 6, 1),
            user=books["owner"],
        )
    error = refused.value.error_dict["effective_from"][0]
    assert error.code == "inventory.costing.fiscal_year_start"
    assert "first day of a fiscal year" in str(error.messages[0])
    assert "1 Jan 2028" in str(error.messages[0])
    assert not CostingSettings._base_manager.filter(organisation=books["org"]).exists()


def test_change_on_a_fiscal_year_start_is_scheduled_and_audited(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        row = change_costing(
            org,
            method=CostingMethod.FIFO,
            per_location=True,
            effective_from=dt.date(2027, 1, 1),
            user=books["owner"],
        )
        assert regime_on(org, dt.date(2026, 12, 31)).method == "average"
        after = regime_on(org, dt.date(2027, 1, 1))
        assert (after.method, after.per_location, after.start) == (
            "fifo",
            True,
            dt.date(2027, 1, 1),
        )
        assert after.scope(7, 3) == (7, 3)
        assert [r.method for r in regimes(org)] == ["average", "fifo"]
        events = AuditEvent.objects.filter(
            organisation=org, object_type="inventory.CostingSettings"
        )
        assert list(events.values_list("action", flat=True)) == [
            "inventory.costingsettings.created"
        ]
        # Editing the scheduled change replaces the row.
        again = change_costing(
            org,
            method=CostingMethod.FIFO,
            per_location=False,
            effective_from=dt.date(2027, 1, 1),
            user=books["owner"],
        )
        assert again.pk == row.pk and not again.per_location


def test_refused_on_or_before_a_date_with_movements(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        MovementService.record(
            [
                MovementLine(
                    books["chair"],
                    books["main"],
                    Decimal("1"),
                    MovementType.RECEIPT,
                    unit_cost=Decimal("5"),
                    contra_account=books["grni"],
                )
            ],
            date=dt.date(2027, 2, 1),
            source_type="tests.source",
            source_id="S",
            user=books["owner"],
        )
        with pytest.raises(InventoryError) as refused:
            change_costing(
                org,
                method=CostingMethod.FIFO,
                per_location=False,
                effective_from=dt.date(2027, 1, 1),
                user=books["owner"],
            )
    assert refused.value.error_dict["effective_from"][0].code == "inventory.costing.movements_after"


def test_refused_when_locked_or_unchanged(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        LockDate(
            organisation=org, module=LockModule.GL, level="everyone", date=dt.date(2027, 1, 31)
        ).save()
        with pytest.raises(InventoryError) as locked:
            change_costing(
                org,
                method=CostingMethod.FIFO,
                per_location=False,
                effective_from=dt.date(2027, 1, 1),
            )
        assert locked.value.error_dict["effective_from"][0].code == "inventory.costing.locked"
        with pytest.raises(InventoryError) as same:
            change_costing(
                org,
                method=CostingMethod.AVERAGE,
                per_location=False,
                effective_from=dt.date(2028, 1, 1),
            )
        assert same.value.error_dict["method"][0].code == "inventory.costing.unchanged"

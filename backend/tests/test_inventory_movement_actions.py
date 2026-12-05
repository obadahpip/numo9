"""H-10-T06 — action services: write-down adjustment drafts (H-04) and the markdown-scenario seam
(H-12, stubbed until it exists).

Acceptance: draft adjustment created, not posted — one draft per location with the Write-down
reason and negative lines (whole on hand or the quantity typed), no movement or stock change until
someone posts it (and then it posts like any adjustment); items without stock are skipped;
refusals name the field; the markdown action refuses with its reason until a provider is
installed, and uses the installed one."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.inventory import analytics_actions as actions
from numo9.inventory.analytics_actions import Pick, create_markdown, create_write_downs
from numo9.inventory.documents import post_adjustment
from numo9.inventory.models import (
    AdjustmentReason,
    InventoryError,
    ReasonCode,
    StockDocumentStatus,
    StockLevel,
    StockMovement,
)
from numo9.inventory.reasons import ensure_reasons
from numo9.tenancy.context import org_context
from tests.movement_helpers import class_books

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 11, 2)


@pytest.fixture
def books() -> dict[str, Any]:
    return class_books()


def pick(books: dict[str, Any], item: str, where: str, qty: str | None = None) -> Pick:
    return Pick(books[item].pk, books[where].pk, D(qty) if qty is not None else None)


def _state(books: dict[str, Any]) -> tuple[int, list[Any]]:
    with org_context(books["org"]):
        return StockMovement.objects.count(), sorted(
            StockLevel.objects.values_list("item_id", "location_id", "qty_on_hand")
        )


def test_write_down_drafts_are_created_not_posted(books: dict[str, Any]) -> None:
    before = _state(books)
    result = create_write_downs(
        books["org"],
        [
            pick(books, "rug", "main"),
            pick(books, "table", "main"),
            pick(books, "lamp", "store", "2"),
            pick(books, "table", "store"),  # back-order: nothing to write down
        ],
        date=DAY,
        reference="Dead stock review",
        user=books["owner"],
    )
    assert _state(books) == before  # no movement, no stock change
    assert result.skipped == [pick(books, "table", "store")]
    main, store = result.drafts
    assert (main.location, store.location) == (books["main"], books["store"])
    for draft in result.drafts:
        adjustment = draft.adjustment
        assert adjustment.status == StockDocumentStatus.DRAFT and adjustment.number == ""
        assert adjustment.reason is not None and adjustment.reason.code == ReasonCode.WRITE_DOWN
        assert (adjustment.date, adjustment.reference) == (DAY, "Dead stock review")
        assert adjustment.created_by == books["owner"]
    with org_context(books["org"]):
        lines = [
            (line.item.code, line.quantity, line.base_qty)
            for line in main.adjustment.lines.order_by("position")
        ]
        assert lines == [("RUG-8", D("-9"), D("-9")), ("TB-200", D("-5"), D("-5"))]
        assert [(x.item.code, x.quantity) for x in store.adjustment.lines.all()] == [
            ("LMP-30", D("-2"))
        ]
        created = AuditEvent.objects.filter(
            organisation=books["org"], object_type="inventory.StockAdjustment"
        ).values_list("action", flat=True)
        assert list(created) == ["inventory.stockadjustment.created"] * 2
    assert [(x.qty, x.estimated_value) for x in main.lines] == [
        (D(9), D("45.00")),
        (D(5), D("25.00")),
    ]
    assert (main.estimated_value, store.estimated_value) == (D("70.00"), D("10.00"))
    # The draft is a normal H-04 draft: posting it writes the stock off.
    posted = post_adjustment(main.adjustment, books["owner"])
    assert posted.status == StockDocumentStatus.POSTED and posted.number.startswith("ADJ-")
    with org_context(books["org"]):
        rug = StockLevel.objects.get(item=books["rug"], location=books["main"])
        assert rug.qty_on_hand == 0


def test_write_down_refusals(books: dict[str, Any]) -> None:
    org = books["org"]
    cases = [
        ([], "items"),
        ([pick(books, "lamp", "store", "7")], "qty"),  # 6 on hand
        ([pick(books, "lamp", "store", "0")], "qty"),
        ([pick(books, "table", "store")], "items"),  # nothing on hand
    ]
    for picks, field in cases:
        with pytest.raises(InventoryError) as refused:
            create_write_downs(org, picks, date=DAY)
        assert list(refused.value.error_dict) == [field], picks
    ensure_reasons(org)  # the refusals above rolled the seeding back with them
    with org_context(org):
        AdjustmentReason.objects.filter(code=ReasonCode.WRITE_DOWN).update(is_active=False)
    with pytest.raises(InventoryError) as refused:
        create_write_downs(org, [pick(books, "rug", "main")], date=DAY)
    assert list(refused.value.error_dict) == ["reason"]


class FakeScenarios:
    available = True

    def __init__(self) -> None:
        self.calls: list[tuple[Any, list[Pick]]] = []

    def create_scenario(self, organisation: Any, picks: list[Pick], user: Any) -> dict[str, Any]:
        self.calls.append((organisation, picks))
        return {"id": "scn-1", "href": "/price-scenarios/scn-1"}


def test_markdown_is_a_documented_seam_until_price_scenarios(books: dict[str, Any]) -> None:
    from numo9.inventory.pricing_markdown import ScenarioMarkdown

    picks = [pick(books, "rug", "main")]
    # H-12-T09 installed price scenarios as the provider; the stub still refuses on its own.
    assert isinstance(actions.markdown_provider(), ScenarioMarkdown)
    installed = actions.set_markdown_provider(actions.UnavailableMarkdown())
    try:
        assert actions.markdown_provider().available is False
        with pytest.raises(actions.MarkdownUnavailable) as refused:
            create_markdown(books["org"], picks)
        assert refused.value.status_code == 409
        assert refused.value.error_list[0].code == "inventory.analytics.markdown_unavailable"
        fake = FakeScenarios()
        actions.set_markdown_provider(fake)
        assert create_markdown(books["org"], picks) == {
            "id": "scn-1",
            "href": "/price-scenarios/scn-1",
        }
        assert fake.calls == [(books["org"], picks)]
    finally:
        actions.set_markdown_provider(installed)
    assert actions.markdown_provider().available is True

"""H-04-T18 — property test: any sequence of receipts, invoice issues, invoice revisions (D-03b),
adjustments, transfers and reversals keeps the two H-04 invariants:

1. **GL inventory = valuation** — per inventory account, the general ledger balance equals the
   Σ total cost of the movements of the items posting there (``numo9.inventory.tieout``);
2. **on hand = Σ movements** — every cached stock level equals the sum of its movements, and
   none is below zero (back-ordering is off).

Operations go through the real services (MovementService, invoice approval and revision hooks,
adjustment / transfer posting and reversal); a refused one (insufficient stock) changes nothing.
Each example runs in its own savepoint on one set of books. A routine run does 40 sequences;
``NUMO9_INVENTORY_PROPERTY_EXAMPLES=1000`` runs the acceptance count (1,000 passed locally, see
the H-04-T18 commit).
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from django.db.models import Sum
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.inventory.accounts import grni_account
from numo9.inventory.documents import post_adjustment, post_transfer, reverse_document
from numo9.inventory.locations import default_location
from numo9.inventory.models import (
    AdjustmentReason,
    InventoryError,
    MovementType,
    StockAdjustment,
    StockAdjustmentLine,
    StockLevel,
    StockMovement,
    StockTransfer,
    StockTransferLine,
)
from numo9.inventory.movements import MovementLine, MovementService
from numo9.inventory.reasons import ensure_reasons
from numo9.inventory.tieout import differences
from numo9.sales.posting import approve
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from tests.inventory_helpers import location, tracked_item
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db
SEQUENCES = int(os.environ.get("NUMO9_INVENTORY_PROPERTY_EXAMPLES", "40"))
D = Decimal

ITEMS = st.sampled_from(["chair", "table"])
PLACES = st.sampled_from(["main", "store"])
QTY = st.integers(min_value=1, max_value=12)
OPS = st.one_of(
    st.tuples(st.just("receipt"), ITEMS, PLACES, QTY, st.sampled_from(["5", "7.5", "12.345678"])),
    st.tuples(st.just("invoice"), ITEMS, QTY),
    st.tuples(st.just("revise"), st.integers(0, 3), QTY),
    st.tuples(st.just("adjust"), ITEMS, PLACES, st.integers(-8, 8).filter(bool)),
    st.tuples(st.just("transfer"), ITEMS, st.booleans(), QTY),
    st.tuples(st.just("reverse"), st.integers(0, 3)),
)


@pytest.fixture
def world() -> dict[str, Any]:
    books = sales_books("Maple & Pine Supply Co.")
    books.update(people(books["org"]))
    org = books["org"]
    books["chair"] = tracked_item(org, purchase_price=D("57.95"))
    books["table"] = tracked_item(org, "TB-200", name="Maple table", purchase_price=D("310"))
    ensure_reasons(org)
    with org_context(org):
        books["main"] = default_location(org)
        books["grni"] = grni_account(org)
        books["count"] = AdjustmentReason.objects.get(code="count")
    books["store"] = location(org, "MTL", "Montréal Store")
    return books


def _refusable(action: Any) -> Any:
    """Run an operation; a refusal (insufficient stock…) leaves everything as it was."""
    try:
        with transaction.atomic():
            return action()
    except InventoryError:
        return None


def apply(w: dict[str, Any], state: dict[str, list[Any]], op: tuple[Any, ...]) -> None:
    org, owner = w["org"], w["owner"]
    kind = op[0]
    with org_context(org):
        if kind == "receipt":
            _, item, where, qty, cost = op
            MovementService.record(
                [MovementLine(w[item], w[where], D(qty), MovementType.RECEIPT, D(cost), w["grni"])],
                date=DAY,
                source_type="tests.receipt",
                source_id="p",
                user=owner,
            )
        elif kind == "invoice":
            _, item, qty = op

            def sell() -> Any:
                made = draft(w, [(str(qty), "100.00", "")])
                line = made.lines.get()
                line.item = w[item]
                line.save()
                return approve(made, owner)

            invoice = _refusable(sell)
            if invoice is not None:
                state["invoices"].append(invoice)
        elif kind == "revise" and state["invoices"]:
            _, index, qty = op
            invoice = state["invoices"][index % len(state["invoices"])]

            def change() -> Any:
                invoice.refresh_from_db()
                opened = build_revision(invoice)
                opened.lines[0]["quantity"] = D(qty)
                opened.reason = f"Quantity {qty}"
                return revise(invoice, opened, owner)

            _refusable(change)
        elif kind == "adjust":
            _, item, where, qty = op

            def adjust() -> Any:
                made = StockAdjustment(
                    organisation=org, date=DAY, location=w[where], reason=w["count"]
                )
                made.save()
                StockAdjustmentLine(
                    organisation=org,
                    adjustment=made,
                    item=w[item],
                    quantity=D(qty),
                    unit_cost=D("9.99") if qty > 0 else None,
                ).save()
                return post_adjustment(made, owner)

            posted = _refusable(adjust)
            if posted is not None:
                state["documents"].append(posted)
        elif kind == "transfer":
            _, item, outward, qty = op
            source, target = ("main", "store") if outward else ("store", "main")

            def move() -> Any:
                made = StockTransfer(
                    organisation=org, date=DAY, from_location=w[source], to_location=w[target]
                )
                made.save()
                StockTransferLine(
                    organisation=org, transfer=made, item=w[item], quantity=D(qty)
                ).save()
                return post_transfer(made, owner)

            posted = _refusable(move)
            if posted is not None:
                state["documents"].append(posted)
        elif kind == "reverse" and state["documents"]:
            document = state["documents"].pop(op[1] % len(state["documents"]))
            _refusable(lambda: reverse_document(document, owner, reason="Property reversal"))


def check(w: dict[str, Any]) -> None:
    org = w["org"]
    assert differences(org) == []  # GL inventory = valuation, per account
    with org_context(org):
        sums = {
            (r["item_id"], r["location_id"]): r["qty"]
            for r in StockMovement.objects.values("item_id", "location_id")
            .annotate(qty=Sum("base_qty"))
            .order_by()
        }
        for level in StockLevel.objects.all():
            key = (level.item_id, level.location_id)
            assert level.qty_on_hand == sums.get(key, 0), key  # on hand = Σ movements
            assert level.qty_on_hand >= 0, key


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
    ],
)
@given(ops=st.lists(OPS, min_size=1, max_size=8))
def test_gl_inventory_equals_valuation_and_on_hand_equals_movements(
    world: dict[str, Any], ops: list[tuple[Any, ...]]
) -> None:
    with transaction.atomic():  # each example in its own savepoint, rolled back
        state: dict[str, list[Any]] = {"invoices": [], "documents": []}
        for op in ops:
            apply(world, state, op)
        check(world)
        transaction.set_rollback(True)

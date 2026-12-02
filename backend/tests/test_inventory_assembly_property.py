"""H-08-T10 — property test: any sequence of builds and unbuilds keeps **GL inventory =
valuation**.

Random sequences of component receipts (some back-dated), builds of 1 … 4 dining sets (with or
without a labour / overhead line, dated around the receipts), unbuilds of an earlier build, sales
of finished sets (so a later unbuild may be refused: the sets are gone) and issues of a component
— each through the real services (``draft_build`` / ``post_build`` / ``unbuild``,
``MovementService``), a refused operation changing nothing. Three configurations: moving average
with one inventory account (components and finished goods net to zero, only labour posts), FIFO
with a separate finished-goods inventory account (Dr finished / Cr component journals) and moving
average per location with the separate account. The hardware kit may be back-ordered, so builds
also issue into negative stock.

After every sequence:

- GL inventory = valuation for every inventory account (``tieout``: no difference);
- for every costing scope, the cached value equals Σ total cost of its movements and the quantity
  Σ base quantities;
- every posted build: its finished-goods receipt (plus any rounding revaluation) carries
  Σ component issue costs + labour, which equal the build's recorded costs;
- every unbuilt build: its movements net to zero value and quantity per item.

A routine run does 20 sequences per configuration; ``NUMO9_ASSEMBLY_PROPERTY_EXAMPLES`` raises it.
"""

from __future__ import annotations

import datetime as dt
import os
from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from django.db.models import Sum
from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st

from numo9.inventory.assembly_builds import draft_build, post_build, unbuild
from numo9.inventory.assembly_models import AssemblyBuild
from numo9.inventory.models import InventoryError, ItemCost, StockDocumentStatus, StockMovement
from numo9.inventory.tieout import tieout
from numo9.items.models import Item
from numo9.ledger.models import Account, AccountSubtype, AccountType
from numo9.orgsettings.locks import LockedPeriod
from numo9.tenancy.context import org_context
from tests.assembly_helpers import DAY, assembly_books, dining_set_bom, receive
from tests.costing_helpers import move, use_method

pytestmark = pytest.mark.django_db
D = Decimal
SEQUENCES = int(os.environ.get("NUMO9_ASSEMBLY_PROPERTY_EXAMPLES", "20"))
SOURCE = "inventory.assembly_build"

COMPONENTS = st.sampled_from(["table", "chair", "kit", "glue"])
COSTS = st.sampled_from(["212.40", "57.95", "3.10", "11.20", "0.01", "7.333333", "199.99"])
SHIFT = st.integers(min_value=-3, max_value=3)
BUILD = st.tuples(
    st.just("build"),
    st.integers(1, 4),
    st.sampled_from(["0", "12.50", "25", "0.07"]),
    SHIFT,
    st.sampled_from(["main", "store"]),
)
OPS = st.lists(
    st.one_of(
        st.tuples(st.just("receive"), COMPONENTS, st.integers(1, 12), COSTS, SHIFT),
        BUILD,
        BUILD,  # twice: builds are what is under test
        st.tuples(st.just("unbuild"), st.integers(0, 6)),
        st.tuples(st.just("sell"), st.integers(1, 3)),
        st.tuples(st.just("issue"), COMPONENTS, st.integers(1, 3)),
    ),
    min_size=1,
    max_size=10,
)
CONFIGS = [("average", False, False), ("fifo", False, True), ("average", True, True)]


@pytest.fixture(
    params=CONFIGS, ids=["average-one-account", "fifo-two-accounts", "average-location-two"]
)
def world(request: pytest.FixtureRequest) -> dict[str, Any]:
    method, per_location, separate = request.param
    books = assembly_books()
    if (method, per_location) != ("average", False):
        use_method(books, method, per_location)
    org = books["org"]
    with org_context(org):
        books["labour"] = Account.objects.filter(code="5000").first() or books["cogs"]
        updates: dict[int, dict[str, Any]] = {books["kit"].pk: {"allow_backorder": True}}
        if separate:
            finished = Account(
                organisation=org,
                code="1410",
                name_i18n={"en-ca": "Finished goods"},
                type=AccountType.ASSET,
                subtype=AccountSubtype.INVENTORY,
            )
            finished.save()
            updates[books["set"].pk] = {"inventory_account": finished}
        for pk, fields in updates.items():
            Item._base_manager.filter(pk=pk).update(**fields)
        for key in ("kit", "set"):
            books[key] = Item.objects.get(pk=books[key].pk)
    dining_set_bom(books, labour_cost=D("25"), absorption_account=books["labour"])
    # Opening stock at both locations so builds go through at first.
    early = DAY - dt.timedelta(days=10)
    for where in ("main", "store"):
        receive(books, "table", "6", "212.40", where=where, day=early)
        receive(books, "chair", "20", "57.95", where=where, day=early)
        receive(books, "kit", "4", "3.10", where=where, day=early)
        receive(books, "glue", "20", "11.20", where=where, day=early)
    return books


def _apply(books: dict[str, Any], built: list[AssemblyBuild], op: tuple[Any, ...]) -> None:
    try:
        with transaction.atomic():
            if op[0] == "receive":
                _, key, qty, cost, shift = op
                receive(books, key, str(qty), cost, day=DAY + dt.timedelta(days=shift))
            elif op[0] == "build":
                _, qty, labour, shift, where = op
                with org_context(books["org"]):
                    draft = draft_build(
                        books["set"],
                        quantity=D(qty),
                        location=books[where],
                        date=DAY + dt.timedelta(days=shift),
                        labour_amount=D(labour) * qty,
                    )
                built.append(post_build(draft, books["owner"]))
            elif op[0] == "unbuild":
                posted = [b for b in built if b.status == StockDocumentStatus.POSTED]
                if posted:
                    target = posted[op[1] % len(posted)]
                    done = unbuild(target, books["owner"], reason="Property")
                    built[built.index(target)] = done
            elif op[0] == "sell":
                move(books, f"-{op[1]}", item=books["set"], day=DAY + dt.timedelta(days=4))
            else:
                _, key, qty = op
                move(books, f"-{qty}", item=books[key], day=DAY + dt.timedelta(days=4))
    except (InventoryError, LockedPeriod):
        pass  # refused (short, finished goods sold, unbuilt twice…): nothing changed


def _check(books: dict[str, Any], built: list[AssemblyBuild]) -> None:
    org = books["org"]
    assert [(str(r.account), r.difference) for r in tieout(org) if r.difference] == []
    with org_context(org):
        for state in ItemCost.objects.all():
            rows = StockMovement.objects.filter(item_id=state.item_id)
            if state.location_id is not None:
                rows = rows.filter(location_id=state.location_id)
            totals = rows.aggregate(q=Sum("base_qty"), v=Sum("total_cost"))
            key = (state.item_id, state.location_id)
            assert state.value == (totals["v"] or 0), key
            assert state.quantity == (totals["q"] or 0), key
        for build in AssemblyBuild.objects.exclude(status=StockDocumentStatus.DRAFT):
            moves = list(
                StockMovement.objects.filter(source_type=SOURCE, source_id=str(build.public_id))
            )
            if build.status == StockDocumentStatus.POSTED:
                issued = -sum((m.total_cost for m in moves if m.item_id != build.item_id), D(0))
                made = sum((m.total_cost for m in moves if m.item_id == build.item_id), D(0))
                assert issued == build.components_cost, build.number
                assert made == build.components_cost + build.labour_amount, build.number
                assert build.total_cost == made, build.number
            else:
                net: dict[int, list[Decimal]] = defaultdict(lambda: [D(0), D(0)])
                for m in moves:
                    net[m.item_id][0] += m.base_qty
                    net[m.item_id][1] += m.total_cost
                assert all(q == 0 and v == 0 for q, v in net.values()), build.number
    assert len(built) == len({b.pk for b in built})


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
    ],
)
@given(ops=OPS)
def test_builds_and_unbuilds_keep_gl_inventory_equal_to_valuation(
    world: dict[str, Any], ops: list[tuple[Any, ...]]
) -> None:
    with transaction.atomic():  # each example in its own savepoint, rolled back
        built: list[AssemblyBuild] = []
        for op in ops:
            _apply(world, built, op)
        _check(world, built)
        # Statistics (pytest --hypothesis-show-statistics): how many builds went through.
        event(f"builds posted: {sum(b.status == StockDocumentStatus.POSTED for b in built)}")
        event(f"builds unbuilt: {sum(b.status == StockDocumentStatus.REVERSED for b in built)}")
        transaction.set_rollback(True)


def test_a_fixed_sequence_builds_unbuilds_and_ties_out() -> None:
    """The property on one known sequence (always run, whatever Hypothesis draws): build 3 with
    labour, receive at a new cost, build 2, unbuild the first, sell one, build 1."""
    books = assembly_books()
    with org_context(books["org"]):
        books["labour"] = Account.objects.filter(code="5000").first() or books["cogs"]
    dining_set_bom(books, labour_cost=D("25"), absorption_account=books["labour"])
    early = DAY - dt.timedelta(days=10)
    for key, qty, cost in (("table", "9", "212.40"), ("chair", "26", "57.95")):
        receive(books, key, qty, cost, day=early)
    for key, qty, cost in (("kit", "8", "3.10"), ("glue", "20", "11.20")):
        receive(books, key, qty, cost, day=early)
    built: list[AssemblyBuild] = []
    for op in (
        ("build", 3, "25", 0, "main"),
        ("receive", "chair", 8, "61.00", 1),
        ("build", 2, "0", 1, "main"),
        ("unbuild", 0),
        ("sell", 1),
        ("build", 1, "12.50", 2, "main"),
    ):
        _apply(books, built, op)
    assert [b.status for b in built] == [
        StockDocumentStatus.REVERSED,
        StockDocumentStatus.POSTED,
        StockDocumentStatus.POSTED,
    ]
    _check(books, built)

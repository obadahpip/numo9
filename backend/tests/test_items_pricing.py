"""H-01-T07 — ``PriceResolver``: the price of an item for (item, contact, date, qty, currency).

Acceptance: a customer price beats the contact's list, which beats the default list, which beats
the base price; a quantity break applies from its minimum quantity; out-of-date or other-currency
prices pass to the next step; the result carries a source label for the UI. Property test
(Hypothesis, on the pure ``pick``): the chosen price always comes from the first step that has a
usable price, and is a usable price of that step with the largest minimum quantity.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.items.models import (
    ContactPriceList,
    CustomerItemPrice,
    Item,
    PriceList,
    PriceListItem,
)
from numo9.items.pricing import SOURCES, Candidate, best_in_step, pick, resolve_price
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact

JAN, JUN, DEC = dt.date(2027, 1, 1), dt.date(2027, 6, 30), dt.date(2027, 12, 31)


def save(org: Organisation, model: type[Any], **fields: Any) -> Any:
    with org_context(org):
        made = model(organisation=org, **fields)
        made.save()
        return made


@pytest.fixture
def org(db: Any) -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def chair(org: Organisation) -> Item:
    made: Item = save(org, Item, code="CH-100", name="Oak dining chair", sales_price=Decimal("150"))
    return made


@pytest.fixture
def cafe(org: Organisation) -> Any:
    with org_context(org):
        return contact(org, "Maple Café")


def resolve(org: Organisation, item: Item, **kwargs: Any) -> Any:
    with org_context(org):
        return resolve_price(item, **kwargs)


def test_precedence_customer_list_default_base(org: Organisation, chair: Item, cafe: Any) -> None:
    other = save(org, Item, code="CH-200", name="Pine chair", sales_price=Decimal("90"))
    base = save(org, PriceList, name="Base", is_default=True)
    wholesale = save(org, PriceList, name="Wholesale")
    save(org, ContactPriceList, contact=cafe, price_list=wholesale)
    save(org, PriceListItem, price_list=base, item=chair, price=Decimal("140"))
    save(org, PriceListItem, price_list=wholesale, item=chair, price=Decimal("120"))
    save(org, CustomerItemPrice, contact=cafe, item=chair, price=Decimal("115"))

    got = resolve(org, chair, contact=cafe, on=JUN)
    assert (got.price, got.source, got.label) == (Decimal("115"), "customer", "Customer price")
    # Without the customer's own price → the contact's list.
    with org_context(org):
        CustomerItemPrice.objects.all().delete()
    got = resolve(org, chair, contact=cafe, on=JUN)
    assert (got.price, got.source, got.label) == (
        Decimal("120"),
        "contact_list",
        "Wholesale price list",
    )
    assert got.skipped == ("customer",)
    # Another customer (no list) → the default list; no contact at all → the default list.
    walk_in = save_contact(org, "Walk-in")
    assert resolve(org, chair, contact=walk_in, on=JUN).source == "default_list"
    got = resolve(org, chair, on=JUN)
    assert (got.price, got.label) == (Decimal("140"), "Base price list (default)")
    # An item on no list → its base price.
    got = resolve(org, other, contact=cafe, on=JUN)
    assert (got.price, got.source, got.label, got.currency) == (
        Decimal("90"),
        "base",
        "Base price",
        "CAD",
    )


def save_contact(org: Organisation, name: str) -> Any:
    with org_context(org):
        return contact(org, name)


def test_quantity_breaks(org: Organisation, chair: Item, cafe: Any) -> None:
    wholesale = save(org, PriceList, name="Wholesale")
    save(org, ContactPriceList, contact=cafe, price_list=wholesale)
    for min_qty, price in (("1", "130"), ("10", "120"), ("50", "100")):
        save(
            org,
            PriceListItem,
            price_list=wholesale,
            item=chair,
            min_qty=Decimal(min_qty),
            price=Decimal(price),
        )
    prices = {
        qty: resolve(org, chair, contact=cafe, on=JUN, qty=qty).price
        for qty in ("1", "9.99", "10", "49", "50", "500")
    }
    assert prices == {
        "1": Decimal("130"),
        "9.99": Decimal("130"),
        "10": Decimal("120"),
        "49": Decimal("120"),
        "50": Decimal("100"),
        "500": Decimal("100"),
    }
    got = resolve(org, chair, contact=cafe, on=JUN, qty=10)
    assert (got.label, got.min_qty) == ("Wholesale price list, from 10", Decimal("10"))


def test_break_above_quantity_passes_to_next_step(
    org: Organisation, chair: Item, cafe: Any
) -> None:
    save(org, CustomerItemPrice, contact=cafe, item=chair, price=Decimal("99"), min_qty=10)
    assert resolve(org, chair, contact=cafe, on=JUN, qty=5).source == "base"
    assert resolve(org, chair, contact=cafe, on=JUN, qty=10).source == "customer"


def test_dates_and_currency(org: Organisation, chair: Item, cafe: Any) -> None:
    save(
        org,
        CustomerItemPrice,
        contact=cafe,
        item=chair,
        price=Decimal("110"),
        valid_from=JAN,
        valid_to=JUN,
    )
    assert resolve(org, chair, contact=cafe, on=JUN).price == Decimal("110")  # inclusive end
    assert resolve(org, chair, contact=cafe, on=DEC).source == "base"
    us = save(org, PriceList, name="US retail", currency="USD", is_default=True)
    save(org, PriceListItem, price_list=us, item=chair, price=Decimal("115"))
    got = resolve(org, chair, contact=cafe, on=DEC, currency="usd")
    assert (got.price, got.currency, got.source) == (Decimal("115"), "USD", "default_list")
    # In CAD the USD list doesn't apply; in EUR nothing does (no conversion before R-01).
    assert resolve(org, chair, contact=cafe, on=DEC, currency="CAD").source == "base"
    none = resolve(org, chair, contact=cafe, on=DEC, currency="EUR")
    assert (none.price, none.source, none.currency) == (None, "none", "EUR")
    assert none.label.startswith("No price set")


def test_tax_inclusive_flag_and_dict(org: Organisation, chair: Item) -> None:
    retail = save(org, PriceList, name="Retail", tax_inclusive=True, is_default=True)
    save(org, PriceListItem, price_list=retail, item=chair, price=Decimal("169.50"))
    got = resolve(org, chair, on=JUN)
    data = got.as_dict()
    assert data["tax_inclusive"] is True
    assert data["price"] == "169.5000"
    assert data["price_list"] == retail.public_id.hex
    assert data["price_list_name"] == "Retail"


def test_deleted_prices_ignored(org: Organisation, chair: Item, cafe: Any) -> None:
    made = save(org, CustomerItemPrice, contact=cafe, item=chair, price=Decimal("99"))
    with org_context(org):
        made.delete()
    assert resolve(org, chair, contact=cafe, on=JUN).source == "base"


# ---- property: the precedence invariant ---------------------------------------------------------

DAYS = st.dates(min_value=dt.date(2027, 1, 1), max_value=dt.date(2027, 12, 31))


@st.composite
def candidates(draw: Any) -> Candidate:
    start = draw(st.none() | DAYS)
    end = draw(st.none() | DAYS)
    if start and end and end < start:
        start, end = end, start
    return Candidate(
        price=Decimal(draw(st.integers(0, 10_000))) / 100,
        currency=draw(st.sampled_from(("CAD", "USD"))),
        min_qty=Decimal(draw(st.sampled_from((1, 5, 10, 50)))),
        valid_from=start,
        valid_to=end,
    )


@settings(max_examples=300, deadline=None)
@given(
    steps=st.lists(st.lists(candidates(), max_size=4), min_size=4, max_size=4),
    on=DAYS,
    qty=st.integers(1, 80),
    currency=st.sampled_from((None, "CAD", "USD")),
)
def test_precedence_invariant(
    steps: list[list[Candidate]], on: dt.date, qty: int, currency: str | None
) -> None:
    quantity = Decimal(qty)
    named = list(zip(SOURCES, steps, strict=True))
    source, chosen, skipped = pick(named, on=on, qty=quantity, currency=currency)

    def usable(c: Candidate) -> bool:
        return c.valid_on(on) and c.min_qty <= quantity and currency in (None, c.currency)

    first = next((name for name, cs in named if any(usable(c) for c in cs)), "none")
    assert source == first
    stop = SOURCES.index(first) if first != "none" else len(SOURCES)
    assert skipped == SOURCES[:stop]
    if chosen is None:
        assert first == "none"
        return
    pool = dict(named)[source]
    assert chosen in pool and usable(chosen)
    assert chosen.min_qty == max(c.min_qty for c in pool if usable(c))
    assert best_in_step(pool, on=on, qty=quantity, currency=currency) == chosen

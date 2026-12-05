"""H-11-T15: EOQ edge cases each end in an explained outcome — D = 0 (no suggestion, explained),
H = 0 or unknown (§3.5: the EOQ divides by it), S missing, missing lead time (organisation
default, flagged), a formula producing NaN / a domain error and one producing a negative value
(guarded, logged, suggestion withheld), no approved formula."""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

import pytest

from numo9.formulas import services
from numo9.inventory.eoq import EoqEngine
from numo9.inventory.models import EoqParameters
from numo9.tenancy.context import org_context
from tests.auth_helpers import make_user
from tests.eoq_helpers import WILSON, eoq_params
from tests.inventory_books import stock_books

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 12, 1)


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def suggest(books: dict[str, Any]) -> Any:
    return EoqEngine(books["org"], on=DAY).suggest(books["chair"], books["main"])


def client_formula(books: dict[str, Any], expression: str) -> None:
    """An approved organisation version of inventory.eoq with ``expression``."""
    author, approver = make_user("author@maple.ca"), make_user("approver@maple.ca")
    platform = services.resolve("inventory.eoq")
    assert platform is not None
    made = services.create_draft(
        key="inventory.eoq", name="Client EOQ", expression=expression, inputs=platform.inputs,
        effective_from=dt.date(2026, 1, 1), organisation=books["org"], user=author,
    )  # fmt: skip
    services.approve(made, approver)


def test_zero_demand_gives_no_suggestion_and_explains(books: dict[str, Any]) -> None:
    eoq_params(books, annual_demand=D(0))
    found = suggest(books)
    assert (found.status, found.eoq, found.qty, found.formulas) == ("no_demand", None, None, {})
    assert found.message == (
        "No demand for CH-100 (D = 0): there is no order quantity to suggest. Enter an annual "
        "demand or wait for sales history."
    )


def test_zero_holding_cost_is_refused_with_the_reason(books: dict[str, Any]) -> None:
    with org_context(books["org"]):  # bypasses clean(), which already refuses H = 0
        EoqParameters._base_manager.bulk_create(
            [EoqParameters(organisation=books["org"], item=books["chair"], **{**WILSON,
                           "holding_cost": D(0)})]
        )  # fmt: skip
    found = suggest(books)
    assert found.status == "no_holding_cost" and found.qty is None
    assert found.message == (
        "The holding cost of CH-100 is 0: the EOQ divides by it. Enter a holding cost above 0."
    )


def test_unknown_holding_cost_and_missing_ordering_cost(books: dict[str, Any]) -> None:
    books["chair"].purchase_price = None
    with org_context(books["org"]):
        books["chair"].save()
    params = eoq_params(books, holding_mode="percent", holding_cost=D(20))
    found = suggest(books)
    assert found.status == "no_holding_cost"
    assert "unknown" in found.message and "unit cost" in found.message
    params.holding_mode, params.holding_cost, params.ordering_cost = "amount", D(2), None
    with org_context(books["org"]):
        params.save()
    found = suggest(books)
    assert found.status == "no_ordering_cost"
    assert found.message == (
        "Enter an ordering cost (S) for CH-100, or a default in the EOQ settings."
    )


def test_missing_lead_time_falls_back_to_the_default_and_is_flagged(books: dict[str, Any]) -> None:
    eoq_params(books, lead_time_days=None)
    found = suggest(books)
    assert found.ok and found.inputs["L"] == D(14)
    assert found.notes == [
        {
            "code": "lead_time_default",
            "text": "No supplier lead time: the organisation default of 14 days is used.",
        }
    ]
    assert found.reorder_point == D("64.49")  # 1200 / 365 × 14 + 1.6449 × 3 × √14 = 46.03 + 18.46


def test_nan_or_domain_error_is_guarded_logged_and_withheld(
    books: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    eoq_params(books, holding_cost=D(3))
    # Valid on the schema's samples (H = 2), no real number for this item's H = 3.
    client_formula(books, "sqrt(2*D*S/H) * sqrt(2.5 - H)")
    with caplog.at_level(logging.WARNING, logger="numo9.inventory.eoq"):
        found = suggest(books)
    assert found.status == "formula_error" and found.qty is None and found.eoq is None
    assert found.message.startswith("The suggestion is withheld: the formula gave no usable result")
    assert "CH-100" in found.message
    assert any("formulas.domain" in r.getMessage() for r in caplog.records)


def test_negative_result_is_guarded_and_withheld(
    books: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    eoq_params(books)
    client_formula(books, "S - D")
    with caplog.at_level(logging.WARNING, logger="numo9.inventory.eoq"):
        found = suggest(books)
    assert found.status == "formula_error" and found.qty is None
    assert "negative result (-1150.00)" in found.message
    assert any("formulas.negative" in r.getMessage() for r in caplog.records)


def test_no_approved_formula_is_explained(books: dict[str, Any]) -> None:
    eoq_params(books)
    platform = services.resolve("inventory.eoq")
    assert platform is not None
    services.retire(platform, None)
    found = suggest(books)
    assert found.status == "no_formula"
    assert found.message == (
        "No approved inventory.eoq formula applies on 2026-12-01: approve one in the Formula "
        "Registry."
    )

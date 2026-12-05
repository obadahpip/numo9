"""G-08-T11 — versioning, recompute on ledger change (stale flag), diff between versions."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.computation import ComputationRefused
from numo9.corptax.versions import (
    computation_of,
    compute,
    diff,
    mark_stale,
    staleness,
    version_of,
)

from .asset_helpers import org_with_chart
from .corptax_helpers import journal, profile, t2_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    t2_books(books)
    return books


def test_compute_keeps_a_version_and_does_not_duplicate(org: Any) -> None:
    first = compute(org, 2026)
    assert (first.number, first.status) == (1, "draft")
    assert first.net_income_for_tax == D("178500.00")
    assert first.taxable_income == D("178500.00")  # no losses
    assert first.federal_tax == D("16065.00")
    assert first.steps["income"]["net_income_for_tax"] == "178500.00"
    assert first.inputs["profile"]["allocations"] == [{"province": "ON", "percent": "100.00"}]
    assert first.inputs["rates"]["ON"][0]["segments"][0]["days"] == 181
    computation = computation_of(org, 2026)
    assert computation is not None and staleness(computation) == []
    again = compute(org, 2026)
    assert again.pk == first.pk  # nothing changed: same version


def test_ledger_change_marks_stale_and_recompute_diffs(org: Any) -> None:
    first = compute(org, 2026)
    journal(org, [("1010", "1000.00", "0", "both"), ("4000", "0", "1000.00", "both")])
    computation = computation_of(org, 2026)
    assert computation is not None and staleness(computation) == ["ledger"]
    second = compute(org, 2026)
    assert second.number == 2 and second.net_income_for_tax == D("179500.00")
    found = diff(first, second)
    changed = {row["key"]: row for row in found["changes"]}
    assert changed["income.accounting_net_income"]["change"] == "1000.00"
    assert changed["income.net_income_for_tax"]["new"] == "179500.00"
    assert changed["federal.total"]["change"] == "90.00"
    assert "income.amortization" not in changed  # unchanged steps are not listed
    assert [row["step"] for row in found["changes"]] == sorted(
        row["step"] for row in found["changes"]
    )
    assert found["inputs"] == []
    assert version_of(computation, 1) == first  # versions retained


def test_input_changes_mark_stale_and_show_in_the_diff(org: Any) -> None:
    first = compute(org, 2026)
    profile(org, [("ON", "70"), ("QC", "30")])
    computation = computation_of(org, 2026)
    assert computation is not None and "marked" in staleness(computation)
    second = compute(org, 2026)
    found = diff(first, second)
    assert [row["key"] for row in found["inputs"]] == ["profile", "rates"]
    assert "provincial.QC" in {row["key"] for row in found["changes"]}
    computation.refresh_from_db()
    assert staleness(computation) == []


def test_cca_change_marks_stale() -> None:
    from numo9.assets.cca_feed import mark_changed

    from .cca_helpers import claim_set

    books = org_with_chart("CCA Co.")
    compute(books, 2026)
    mark_changed(claim_set(books), "saved")
    computation = computation_of(books, 2026)
    assert computation is not None
    assert set(staleness(computation)) >= {"cca", "marked"}
    assert computation.stale_reason == "cca"
    assert mark_stale(books, None, "payments") == 1


def test_loss_to_apply_is_kept_and_refused_above_the_maximum(org: Any) -> None:
    from numo9.assets.cca_models import LossCarryForward
    from numo9.tenancy.context import org_context

    with org_context(org):
        LossCarryForward(organisation=org, tax_year=2024, amount_created=D("8500.00")).save()
    full = compute(org, 2026)
    assert full.taxable_income == D("170000.00")
    part = compute(org, 2026, loss_to_apply=D("500.00"))
    assert part.taxable_income == D("178000.00")
    assert compute(org, 2026).pk == part.pk  # the input is kept
    with pytest.raises(ComputationRefused) as error:
        compute(org, 2026, loss_to_apply=D("8500.01"))
    assert error.value.code == "tax.corporate.loss_too_much"
    assert error.value.extra["maximum"] == "8500.00"


def test_missing_rate_is_refused() -> None:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    books = org_with_chart("March Co.")
    with org_context(books):
        settings = get_settings(books)
        settings.fye_month, settings.fye_day = 3, 31
        settings.save()
    with pytest.raises(ComputationRefused) as error:
        compute(books, 2026)
    assert error.value.code == "tax.corporate.rate_missing"
    assert computation_of(books, 2026) is None  # nothing written
    assert dt.date(2025, 4, 1).isoformat() in error.value.message

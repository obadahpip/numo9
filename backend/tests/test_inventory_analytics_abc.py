"""H-09-T07 — ABC classification with configurable thresholds.

Acceptance: the 80 / 15 / 5 split on a fixture is correct — an item is A while the revenue ranked
above it is under 80 %, B under 95 %, C after (the item crossing a threshold keeps the upper
class); zero / negative revenue is C; changed thresholds change the classes; invalid thresholds
are refused; the organisation's thresholds apply to a ranking."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.inventory.analytics_abc import apply, classify, set_thresholds, summary, thresholds
from numo9.inventory.analytics_models import AnalyticsSettings
from numo9.inventory.analytics_rankings import RankingQuery, RankRow, rankings
from numo9.inventory.models import InventoryError
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.analytics_helpers import NOV, ranking_books

D = Decimal
#: Ten items, revenue 1,000 in total.
REVENUES = ["400", "200", "100", "80", "70", "50", "40", "30", "20", "10"]


def rows(revenues: list[str]) -> list[RankRow]:
    out, running = [], D(0)
    for n, revenue in enumerate(revenues, 1):
        running += D(revenue)
        out.append(
            RankRow(
                item_id=n, code=f"SKU-{n:02d}", name=f"Item {n}", item_type="tracked", rank=n,
                previous_rank=None, qty=D(1), revenue=D(revenue), cogs=D(0), margin=D(revenue),
                margin_pct=None, previous_value=None, cumulative_revenue=running,
            )
        )  # fmt: skip
    return out


def test_80_15_5_split_on_the_fixture() -> None:
    classes = classify(rows(REVENUES))
    # before: 0, 40, 60, 70, 78 % → A (the 5th crosses 80 %); 85, 90, 94 % → B; 97, 99 % → C
    assert "".join(classes[n] for n in range(1, 11)) == "AAAAABBBCC"


def test_summary_counts_and_shares() -> None:
    from dataclasses import replace

    ranked = rows(REVENUES)
    classes = classify(ranked)
    got = summary([replace(r, abc=classes[r.item_id]) for r in ranked])
    assert {k: (v["items"], v["revenue"], v["share"]) for k, v in got.items()} == {
        "A": (5, D("850"), D("85.0")),
        "B": (3, D("120"), D("12.0")),
        "C": (2, D("30"), D("3.0")),
    }


def test_other_thresholds() -> None:
    classes = classify(rows(REVENUES), D("50"), D("30"))
    assert (
        "".join(classes[n] for n in range(1, 11)) == "AABBBCCCCC"
    )  # before: 0, 40 | 60, 70, 78 | 85 …


def test_zero_and_negative_revenue_are_c() -> None:
    classes = classify(rows(["100", "0", "-20"]))
    assert classes == {1: "A", 2: "C", 3: "C"}
    assert set(classify(rows(["0", "-5"])).values()) == {"C"}


@pytest.mark.django_db
def test_thresholds_default_change_and_refusals() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    assert thresholds(org) == (D("80"), D("15"))
    chosen = set_thresholds(org, D("70"), D("20"))
    assert thresholds(org) == (D("70"), D("20")) and chosen.abc_c == D("10")
    set_thresholds(org, D("75.5"), D("20"))  # the same row, changed
    with org_context(org):
        assert AnalyticsSettings.objects.count() == 1
    for a, b in (("0", "10"), ("80", "20"), ("90", "-1"), ("50.123", "10")):
        with pytest.raises(InventoryError):
            set_thresholds(org, D(a), D(b))
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        AnalyticsSettings._base_manager.filter(organisation=org).update(abc_a=D("95"))


@pytest.mark.django_db
def test_the_organisations_thresholds_apply_to_a_ranking() -> None:
    books: dict[str, Any] = ranking_books()
    result = rankings(books["org"], RankingQuery(*NOV))
    # chair 500 (0 % before), install 200 (48.1 %), table 150 (67.3 %), stain 100 (81.7 %),
    # lamp 90 (91.3 %)
    assert [(r.code, r.abc) for r in apply(result, books["org"])] == [
        ("CH-100", "A"), ("INST", "A"), ("TB-200", "A"), ("PT-500", "B"), ("LMP-30", "B"),
    ]  # fmt: skip
    set_thresholds(books["org"], D("50"), D("30"))
    assert [r.abc for r in apply(result, books["org"])] == ["A", "A", "B", "C", "C"]

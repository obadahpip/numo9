"""N-08-T10 — T4A Summary.

Acceptance: totals tie (Summary = Σ current slips, cancelled and replaced slips excluded) — unit +
a Hypothesis property. Also: lines 088 (count), 101 (other information), 022 / 082 and the
difference (086 balance due / 084 overpayment) through the N-07 remittance seam, nothing invented
without it, the stored SlipSummary updated while open and amended once generated.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from numo9.yearend import summaries
from numo9.yearend.models import ReportType, SlipSummary, SlipType, SlipYearStatus
from numo9.yearend.summaries import compute_summary, save_summary
from tests.yearend_helpers import employer, slip, slip_year

pytestmark = pytest.mark.django_db
D = Decimal


def supplier(org: Any, name: str) -> Contact:
    with org_context(org):
        made: Contact = Contact.objects.create(
            organisation=org, display_name=name, roles=["supplier"]
        )
        return made


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    year = slip_year(org)
    a, b, c = (supplier(org, n) for n in ("Lakeview Design", "Northern Holdings", "Cedar Supply"))
    slip(year, slip_type=SlipType.T4A, contact=a, boxes={"048": "4500.00", "028": "120.00"})
    slip(year, slip_type=SlipType.T4A, contact=b, boxes={"048": "1999.99", "022": "300.00"})
    replaced = slip(year, slip_type=SlipType.T4A, contact=c, boxes={"048": "1000.00"})
    with org_context(org):
        replaced.is_current = False
        replaced.save(update_fields=["is_current", "updated_at"])
    slip(
        year,
        slip_type=SlipType.T4A,
        contact=c,
        boxes={},
        report_type=ReportType.CANCELLED,
        replaces=replaced,
        reason="Paid by the parent company",
    )
    return {"org": org, "year": year}


def test_totals_tie_and_lines(ctx: dict[str, Any]) -> None:
    result = compute_summary(ctx["year"], SlipType.T4A)
    assert result.slip_count == 2
    assert result.totals == {"022": D("300.00"), "048": D("6499.99"), "028": D("120.00")}
    assert list(result.totals) == ["022", "048", "028"]
    assert result.lines == {"022": D("300.00"), "048": D("6499.99"), "088": 2, "101": D("120.00")}
    assert result.remittances is None and result.difference is None


def test_remittance_seam_gives_the_difference(ctx: dict[str, Any], monkeypatch: Any) -> None:
    monkeypatch.setitem(summaries.REMITTANCE_PROVIDERS, SlipType.T4A, lambda org, year: D("250.00"))
    result = compute_summary(ctx["year"], SlipType.T4A)
    assert result.difference == D("50.00")
    assert result.lines["082"] == D("250.00") and result.lines["086"] == D("50.00")
    monkeypatch.setitem(summaries.REMITTANCE_PROVIDERS, SlipType.T4A, lambda org, year: D("400"))
    over = compute_summary(ctx["year"], SlipType.T4A)
    assert over.difference == D("-100.00") and over.lines["084"] == D("100.00")


def test_saved_summary_updates_then_amends(ctx: dict[str, Any]) -> None:
    org, year = ctx["org"], ctx["year"]
    first = save_summary(year, SlipType.T4A)
    assert first.report_type == ReportType.ORIGINAL and first.slip_count == 2
    assert first.totals == {"022": "300.00", "048": "6499.99", "028": "120.00"}
    slip(year, slip_type=SlipType.T4A, contact=supplier(org, "Pine Ltd"), boxes={"048": "1.00"})
    again = save_summary(year, SlipType.T4A)
    assert again.pk == first.pk and again.slip_count == 3
    with org_context(org):
        year.transition(SlipYearStatus.REVIEWED)
        year.transition(SlipYearStatus.GENERATED)
    assert save_summary(year, SlipType.T4A).pk == first.pk  # unchanged: same Summary
    slip(year, slip_type=SlipType.T4A, contact=supplier(org, "Oak Ltd"), boxes={"048": "2.00"})
    amended = save_summary(year, SlipType.T4A)
    assert amended.pk != first.pk and amended.report_type == ReportType.AMENDED
    with org_context(org):
        assert SlipSummary.objects.filter(is_current=True).count() == 1
        assert SlipSummary.objects.count() == 2


amounts = st.decimals(min_value=D("0.01"), max_value=D("99999.99"), places=2)
slip_boxes = st.dictionaries(
    st.sampled_from(["016", "018", "020", "022", "048", "028", "105"]),
    amounts,
    min_size=1,
    max_size=4,
)


@settings(
    max_examples=15, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(st.lists(slip_boxes, min_size=1, max_size=6))
def test_property_summary_equals_sum_of_slips(boxes_list: list[dict[str, Decimal]]) -> None:
    org = employer(f"Prop Co {id(boxes_list)}")
    year = slip_year(org)
    for i, boxes in enumerate(boxes_list):
        slip(
            year,
            slip_type=SlipType.T4A,
            contact=supplier(org, f"S{i}"),
            boxes={k: str(v) for k, v in boxes.items()},
        )
    result = compute_summary(year, SlipType.T4A)
    expected: dict[str, Decimal] = {}
    for boxes in boxes_list:
        for code, value in boxes.items():
            expected[code] = expected.get(code, D("0")) + value
    assert result.totals == expected and result.slip_count == len(boxes_list)
    assert result.lines["101"] == sum(
        (v for c, v in expected.items() if c in {"028", "105"}), D("0")
    )

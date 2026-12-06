"""N-08-T13 — T5 Summary.

Acceptance: totals tie (Summary = Σ current T5 slips; cancelled / replaced excluded) — unit +
Hypothesis property; line 21 = number of slips; no remittances or difference for T5; stored as
the current T5 SlipSummary.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.tenancy.context import org_context
from numo9.yearend.models import ReportType, SlipType, T5Recipient
from numo9.yearend.summaries import compute_summary, save_summary
from numo9.yearend.t5_slips import t5_boxes
from tests.yearend_helpers import employer, slip, slip_year

pytestmark = pytest.mark.django_db
D = Decimal


def recipient(org: Any, name: str) -> T5Recipient:
    with org_context(org):
        row = T5Recipient(organisation=org, recipient_type="3", business_name=name)
        row.save()
        return row


def as_text(boxes: dict[str, Decimal]) -> dict[str, str]:
    return {k: f"{v:.2f}" for k, v in boxes.items()}


def test_t5_summary_totals_tie() -> None:
    org = employer()
    year = slip_year(org)
    a, b, c = (recipient(org, n) for n in ("Alpha Inc.", "Beta Inc.", "Gamma Inc."))
    slip(
        year,
        slip_type=SlipType.T5,
        recipient=a,
        boxes=as_text(
            t5_boxes({"eligible_dividend": D("5000"), "other_dividend": D("1000")}, 2026)
        ),
    )
    slip(
        year,
        slip_type=SlipType.T5,
        recipient=b,
        boxes=as_text(t5_boxes({"interest": D("500")}, 2026)),
    )
    gone = slip(year, slip_type=SlipType.T5, recipient=c, boxes={"13": "75.00"})
    with org_context(org):
        gone.is_current = False
        gone.save(update_fields=["is_current", "updated_at"])
    slip(
        year,
        slip_type=SlipType.T5,
        recipient=c,
        boxes={},
        report_type=ReportType.CANCELLED,
        replaces=gone,
        reason="Paid to the wrong holder",
    )
    result = compute_summary(year, SlipType.T5)
    assert result.slip_count == 2
    assert result.totals == {
        "10": D("1000.00"),
        "11": D("1150.00"),
        "12": D("103.85"),
        "13": D("500.00"),
        "24": D("5000.00"),
        "25": D("6900.00"),
        "26": D("1036.37"),
    }
    assert result.lines["21"] == 2 and result.lines["13"] == D("500.00")
    assert result.remittances is None and result.difference is None
    stored = save_summary(year, SlipType.T5)
    assert stored.slip_count == 2 and stored.totals["25"] == "6900.00" and stored.difference is None


kinds = st.dictionaries(
    st.sampled_from(["eligible_dividend", "other_dividend", "interest"]),
    st.decimals(min_value=D("0.01"), max_value=D("500000"), places=2),
    min_size=1,
)


@settings(
    max_examples=15, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(st.lists(kinds, min_size=1, max_size=5))
def test_property_t5_summary_equals_sum_of_slips(per_recipient: list[dict[str, Decimal]]) -> None:
    org = employer(f"T5 Prop {id(per_recipient)}")
    year = slip_year(org)
    expected: dict[str, Decimal] = {}
    for i, totals in enumerate(per_recipient):
        boxes = t5_boxes(totals, 2026)
        for code, value in boxes.items():
            expected[code] = expected.get(code, D("0")) + value
        slip(year, slip_type=SlipType.T5, recipient=recipient(org, f"R{i}"), boxes=as_text(boxes))
    result = compute_summary(year, SlipType.T5)
    assert result.totals == expected
    assert result.lines["21"] == len(per_recipient)

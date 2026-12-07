"""O-05-T03 — ``PortalActionFeed``: every pending item of the fixture, in priority order, each with
what the person may do. Acceptance: "Feed lists all pending items from fixtures in order"."""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.portal import feed
from numo9.portal.feed import FeedItem, FeedSource, action_feed, register_source
from tests.portal_feed_helpers import TODAY, feed_world
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    from numo9.practice import catalogue

    monkeypatch.setattr(catalogue, "today", lambda: TODAY)
    return EngagementWorld()


def test_owner_sees_every_pending_item_in_priority_order(w: EngagementWorld) -> None:
    ctx = feed_world(w)
    body = action_feed(ctx["org"], w.ana, TODAY)
    rows = [(r["source"], r["action"], r["can_act"]) for r in body["items"]]
    assert rows == [
        ("signatures", "sign", True),
        ("tax_payments", "approve", True),
        ("bill", "approve", True),
        ("document_requests", "upload", True),
        ("bills_due", "pay", True),
        ("subscription", "choose", True),
    ]
    sign, tax, bill, docs, due, trial = body["items"]
    assert sign["id"] == str(ctx["letter"].public_id)
    assert (
        sign["href"] == f"/portal/{ctx['org'].public_id}/documents/sign/{ctx['letter'].public_id}"
    )
    assert tax["id"] == str(ctx["tax_payment"].public_id) and tax["amount"] == "1234.56"
    assert tax["due_date"] == "2026-12-16" and not tax["overdue"]
    assert bill["id"] == str(ctx["waiting_bill"].public_id) and bill["amount"] == "3000.00"
    assert docs["left"] == 3 and docs["subtitle"] == "Lakeview CPA · 0 of 3 done"
    assert due["amount"] == "650.00" and due["count"] == 2 and due["overdue_count"] == 1
    assert due["overdue"] is True  # the first is overdue
    assert trial["title"] == "Your trial ends in 3 days"
    assert body["count"] == 6 and body["actionable"] == 6


def test_a_sales_clerk_sees_only_what_their_role_opens(w: EngagementWorld) -> None:
    ctx = feed_world(w)
    body = action_feed(ctx["org"], w.clerk, TODAY)
    rows = [(r["source"], r["can_act"], r["blocked"]) for r in body["items"]]
    # Only an Owner signs; the clerk may read documents but not upload; no tax payments, bills or
    # billing for a sales role.
    assert rows == [("signatures", False, "owner_only"), ("document_requests", False, "permission")]
    assert body["actionable"] == 0


def test_the_submitter_does_not_get_their_own_approval(w: EngagementWorld) -> None:
    ctx = feed_world(w)
    sources = [r["source"] for r in action_feed(ctx["org"], ctx["dana"], TODAY)["items"]]
    assert "bill" not in sources  # Dana submitted it: someone else's turn
    tax = [
        r
        for r in action_feed(ctx["org"], ctx["dana"], TODAY)["items"]
        if r["source"] == "tax_payments"
    ]
    assert tax and tax[0]["can_act"] is False  # she started it: never self-approved


def test_overdue_first_inside_a_priority_and_the_extension_point() -> None:
    today = dt.date(2026, 12, 6)

    def items(_ctx: object) -> list[FeedItem]:
        return [
            FeedItem(
                "service", "b", "B later", "", "pay", "/x", 35, due_date=today + dt.timedelta(5)
            ),
            FeedItem("service", "c", "C none", "", "pay", "/x", 35),
            FeedItem(
                "service", "a", "A overdue", "", "pay", "/x", 35, due_date=today - dt.timedelta(1)
            ),
        ]

    saved = dict(feed._sources)
    try:
        feed._sources.clear()
        register_source(FeedSource("service_purchases", items))  # P-03's seam
        from numo9.tenancy.models import Organisation

        org = Organisation.objects.create(name="Solo")
        body = action_feed(org, None, today)
        assert [r["id"] for r in body["items"]] == ["a", "b", "c"]
        assert body["items"][0]["overdue"] is True
        assert {r["source"] for r in body["items"]} == {"service_purchases"}
    finally:
        feed._sources.clear()
        feed._sources.update(saved)

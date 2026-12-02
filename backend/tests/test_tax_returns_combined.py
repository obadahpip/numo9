"""G-04-T09 — the combined GST/HST + QST period view for a Quebec registrant
(``GET tax/returns/combined?year=``): both registrations side by side, each with its own
frequency — quarterly GST/HST, monthly QST — and each period's current return with its net tax;
an Ontario organisation sees its GST/HST registration alone."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.tax import returns
from tests.qst_helpers import june_qst_books, period_of

pytestmark = pytest.mark.django_db


def _client(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def test_both_registrations_with_their_own_frequencies() -> None:
    books = june_qst_books()
    returns.prepare(books["period"], books["owner"])
    returns.prepare(books["gst_period"], books["owner"])
    may = period_of(books["qst"], dt.date(2026, 5, 1))
    filed = returns.prepare(may, books["owner"])
    returns.file(returns.review(filed, books["adviser"]), books["owner"], confirmation_no="RQ-5")
    url = f"/api/v1/o/{books['org'].public_id}/tax/returns/combined"
    answer = _client(books["owner"]).get(url, {"year": "2026"})
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["year"] == 2026
    gst, qst = body["registrations"]
    assert (gst["type"], gst["frequency"], len(gst["periods"])) == ("rt", "quarterly", 4)
    assert (qst["type"], qst["frequency"], len(qst["periods"])) == ("qst", "monthly", 12)
    q2 = next(p for p in gst["periods"] if p["start"] == "2026-04-01")
    assert q2["end"] == "2026-06-30" and q2["return"]["status"] == "draft"
    assert q2["return"]["net_tax"] == "66.50"  # GST/HST 89.00 − ITCs 22.50
    june = next(p for p in qst["periods"] if p["start"] == "2026-06-01")
    assert (june["return"]["net_tax"], june["return"]["payment"]) == ("54.86", "54.86")
    may_row = next(p for p in qst["periods"] if p["start"] == "2026-05-01")
    assert (may_row["status"], may_row["locked"], may_row["return"]["status"]) == (
        "filed",
        True,
        "filed",
    )
    assert next(p for p in qst["periods"] if p["start"] == "2026-07-01")["return"] is None
    assert _client(books["owner"]).get(url, {"year": "x"}).status_code == 400


def test_an_ontario_organisation_sees_gst_alone() -> None:
    from tests.tax_report_helpers import june_books

    books = june_books()
    body = _client(books["owner"]).get(
        f"/api/v1/o/{books['org'].public_id}/tax/returns/combined", {"year": "2026"}
    )
    assert [r["type"] for r in body.json()["registrations"]] == ["rt"]

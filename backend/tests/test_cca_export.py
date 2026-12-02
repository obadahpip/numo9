"""I-03-T22 — Schedule 8 export (PDF / XLSX through the K-01 report engine) with totals equal to
the screen's, and the data feed G-07 / G-08 read."""

from __future__ import annotations

import io
import re
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.cca_feed import schedule8_feed
from numo9.assets.cca_posting import post_claims

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal
KEYS = [
    "opening_ucc",
    "additions",
    "dispositions",
    "adjustments",
    "ucc_before_cca",
    "max_cca",
    "claim",
    "closing_ucc",
    "recapture",
    "terminal_loss",
]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    ni_500(org)
    full_claim_pools(org)
    client = APIClient()
    client.force_authenticate(member(org, "owner@maple.ca", "owner"))
    return {
        "org": org,
        "api": client,
        "screen": f"/api/v1/o/{org.public_id}/tax/cca/2026",
        "report": f"/api/v1/o/{org.public_id}/reports/cca-schedule",
    }


def test_export_totals_equal_the_screen(ctx: dict[str, Any]) -> None:
    import pypdf
    from openpyxl import load_workbook

    api = ctx["api"]
    screen = api.get(ctx["screen"]).data
    ran = api.get(f"{ctx['report']}/run", {"tax_year": 2026})
    assert ran.status_code == 200, ran.data
    body = ran.data
    assert [c["key"] for c in body["columns"]] == KEYS
    totals = dict(zip(KEYS, body["totals"][0]["values"], strict=True))
    assert totals == {key: screen["totals"][key] for key in KEYS}
    assert (
        body["rows"][0]["label"].startswith("Class 8") and "(20.00 %)" in body["rows"][0]["label"]
    )
    assert (
        body["rows"][1]["label"].startswith("Class 10") and "(30.00 %)" in body["rows"][1]["label"]
    )
    xlsx = api.get(f"{ctx['report']}/export", {"tax_year": 2026, "file": "xlsx"})
    assert xlsx.status_code == 200
    rows = list(load_workbook(io.BytesIO(xlsx.content)).active.iter_rows(values_only=True))
    eight = next(r for r in rows if str(r[0]).startswith("Class 8"))
    assert [D(str(v)).quantize(D("0.01")) for v in eight[1:11]] == [
        D(v) for v in body["rows"][0]["values"]
    ]
    total = next(r for r in rows if r[0] == "Total")
    assert str(total[7]).startswith("=SUM(")  # CCA claimed: a formula over the class rows
    pdf = api.get(f"{ctx['report']}/export", {"tax_year": 2026, "file": "pdf"})
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    text = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf.content)).pages)
    flat = re.sub(r"\s+", "", text)
    assert "CCAschedule(Schedule8)" in flat
    # The PDF's total row prints the screen's totals.
    assert screen["totals"]["claim"] == "1800.00" and screen["totals"]["closing_ucc"] == "10866.67"
    assert "$1,800.00$1,800.00$10,866.67" in flat


def test_tax_year_defaults_to_this_year_and_is_checked(ctx: dict[str, Any]) -> None:
    from django.utils import timezone

    ran = ctx["api"].get(f"{ctx['report']}/run").data
    assert ran["params"]["tax_year"] in (None, timezone.now().year)
    assert ctx["api"].get(f"{ctx['report']}/run", {"tax_year": "abc"}).status_code == 400


def test_export_needs_the_tax_product(ctx: dict[str, Any]) -> None:
    from tests.entitlement_helpers import package, subscribe

    subscribe(ctx["org"], package("books_only", ["accounting"], "Books only"))
    for path in ("run", "export"):
        refused = ctx["api"].get(f"{ctx['report']}/{path}", {"tax_year": 2026, "file": "pdf"})
        assert refused.status_code == 402 and refused.data["product"] == "tax"


def test_feed_for_g07_g08_open_then_posted(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    feed = schedule8_feed(org, 2026)
    assert (feed.status, feed.posted, feed.feed_version) == ("draft", False, 0)
    assert [line.class_no for line in feed.lines] == ["8", "10"]
    assert (feed.claim_total, feed.closing_ucc_total) == (D("1800.00"), D("10866.67"))
    assert (feed.recapture_total, feed.terminal_loss_total) == (D("0"), D("0"))
    assert (feed.ni_before_cca, feed.ni_after_cca, feed.loss_carry_forward) == (
        D("500.00"),
        D("-1300.00"),
        D("1300.00"),
    )
    assert feed.lines[0].ucc_before_cca == D("10000.00")
    post_claims(org, 2026)
    posted = schedule8_feed(org, 2026)
    assert posted.posted and posted.status == "posted" and posted.feed_version == 1
    assert (posted.ni_before_cca, posted.ni_after_cca, posted.loss_carry_forward) == (
        D("500.00"),
        D("-1300.00"),
        D("1300.00"),
    )
    # Same figures as the export.
    from numo9.reports.engine import registry

    result = registry.get("cca_schedule").run(org, {"tax_year": 2026})
    assert result.totals[0].values[6] == posted.claim_total

"""O-05-T06 — the portal's invoices: the current revision with the Revised badge data and the
superseded versions, each revision as issued (superseded → read-only, named successor), the pay
link flag. Acceptance: "101 shows 'Revised → 101-1'; superseded watermark"."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.tenancy.sweep import run_sweep
from tests.portal_helpers import browser
from tests.portal_invoice_helpers import invoice_books

pytestmark = pytest.mark.django_db


def _rows(person: Any, org: Any) -> list[dict[str, Any]]:
    answer = browser(person).get(f"/api/v1/o/{org.public_id}/portal/invoices")
    assert answer.status_code == 200, answer.content
    rows: list[dict[str, Any]] = answer.json()["invoices"]
    return rows


def test_list_shows_the_current_revision_and_what_it_replaced() -> None:
    books = invoice_books()
    org, revised, plain = books["org"], books["revised"], books["plain"]
    rows = {r["id"]: r for r in _rows(books["owner"], org)}
    assert str(books["draft"].public_id) not in rows  # drafts aren't issued
    row = rows[str(revised.public_id)]
    original = revised.number
    assert row["number"] == f"{original}-1" and row["original_number"] == original
    assert row["revised"] is True and row["revision"] == 1
    assert [(s["revision"], s["number"]) for s in row["superseded"]] == [(0, original)]
    assert row["superseded"][0]["superseded_at"]
    assert row["total"] == "1017.00" and row["amount_due"] == "1017.00"
    assert row["can_share_link"] is False  # no connected payment gateway
    other = rows[str(plain.public_id)]
    assert other["revised"] is False and other["superseded"] == []
    assert other["number"] == plain.number and other["total"] == "113.00"


def test_each_revision_as_issued_and_the_superseded_one_is_read_only() -> None:
    books = invoice_books()
    org, revised = books["org"], books["revised"]
    url = f"/api/v1/o/{org.public_id}/portal/invoices/{revised.public_id}"
    current = browser(books["owner"]).get(url).json()
    assert (current["current"], current["superseded"], current["revision"]) == (True, False, 1)
    assert current["number"] == f"{revised.number}-1" and current["total"] == "1017.00"
    assert current["lines"][0]["quantity"] == "9"
    old = browser(books["owner"]).get(url, {"revision": 0}).json()
    assert (old["current"], old["superseded"]) == (False, True)
    assert old["number"] == revised.number and old["total"] == "1130.00"
    assert old["replaced_by"] == f"{revised.number}-1"
    assert old["current_number"] == f"{revised.number}-1"
    assert old["lines"][0]["quantity"] == "10"
    assert "read-only" in old["note"]
    assert [(r["revision"], r["current"]) for r in old["revisions"]] == [(0, False), (1, True)]
    assert browser(books["owner"]).get(url, {"revision": 7}).status_code == 404
    assert browser(books["owner"]).get(url, {"revision": "x"}).status_code == 404


def test_roles_without_invoices_get_403_and_strangers_404() -> None:
    books = invoice_books()
    org = books["org"]
    url = f"/api/v1/o/{org.public_id}/portal/invoices"
    assert browser(books["employee"]).get(url).status_code == 403  # no sales.invoices.view
    assert browser(books["adviser"]).get(url).status_code == 404  # practice: not a portal member


def test_tenant_sweep_of_the_portal_routes() -> None:
    results = run_sweep(urlconf="tests.portal_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []

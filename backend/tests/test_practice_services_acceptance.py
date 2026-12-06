"""O-01-T16 — the service catalogue's acceptance tests in one place.

- **Price boundary**: the price on the last day of a row and on the first day of the next one;
  a price scheduled in the future never changes what a purchase or engagement made today uses
  (deliverable acceptance: "price changes dated in the future don't affect open engagements" —
  O-02 snapshots ``ensure_purchasable(service, day).amount`` at the engagement date).
- **Archived not purchasable**: refused with ``practice.service.archived``, purchasable again
  after undo; a deleted service is never purchasable.
- **Non-registered practice tax warning**: tax code forced to ``sales.out_of_scope`` with the
  ``practice.service.not_registered`` warning, through the API too; registering the billing
  organisation lets a real sales code through.
- **Cross-practice access**: 404 (also proven route by route by the practice sweep in
  ``test_practice_services_api.py``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from numo9.orgsettings.models import TaxRegistration
from numo9.practice import catalogue
from numo9.practice.settings import set_billing_organisation
from numo9.tenancy.context import org_context
from tests.practice_helpers import registered_books
from tests.workspace_helpers import client_org, practice, user

pytestmark = pytest.mark.django_db

D = dt.date


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> dict[str, dt.date]:
    now = {"today": D(2026, 12, 6)}
    monkeypatch.setattr(catalogue, "today", lambda: now["today"])
    return now


def _service(firm: Any, **fields: Any) -> Any:
    values: dict[str, Any] = {
        "name": "Monthly bookkeeping",
        "code": "SVC-001",
        "billing_type": "monthly",
        "default_tax_code": "sales.ON.standard",
        "price": "350.00",
        **fields,
    }
    return catalogue.create_service(firm, **values)


def test_price_boundary_and_future_prices_leave_today_alone(clock: dict[str, dt.date]) -> None:
    firm = practice("Lakeview CPA")
    registered_books(firm)
    svc = _service(firm).service
    engagement_price = catalogue.ensure_purchasable(svc, clock["today"]).amount  # snapshot
    catalogue.schedule_price(svc, "375.00", D(2027, 1, 1))
    assert catalogue.ensure_purchasable(svc, clock["today"]).amount == engagement_price
    last, first = catalogue.price_on(svc, D(2026, 12, 31)), catalogue.price_on(svc, D(2027, 1, 1))
    assert last is not None and last.amount == Decimal("350.00")
    assert first is not None and first.amount == Decimal("375.00")
    clock["today"] = D(2027, 1, 1)  # the day it starts: purchases use the new price
    assert catalogue.ensure_purchasable(svc).amount == Decimal("375.00")


def test_archived_and_deleted_services_are_not_purchasable(clock: dict[str, dt.date]) -> None:
    firm = practice("Lakeview CPA")
    svc = _service(firm).service
    catalogue.archive_service(svc)
    with pytest.raises(ValidationError) as refused:
        catalogue.ensure_purchasable(svc)
    assert refused.value.code == "practice.service.archived"
    catalogue.unarchive_service(svc)
    assert catalogue.is_purchasable(svc)
    catalogue.delete_service(svc)
    assert not catalogue.is_purchasable(svc)


def test_non_registered_practice_gets_the_out_of_scope_warning(clock: dict[str, dt.date]) -> None:
    admin = user("oa@small.ca")
    firm = practice("Small Books Co.", admin)
    books = client_org(firm, "Small Books Co. (books)")
    set_billing_organisation(firm, books)
    browser = Client()
    browser.force_login(admin)
    created = browser.post(
        "/api/v1/practice/services",
        {
            "practice": str(firm.public_id),
            "name": "GST/HST return",
            "billing_type": "quarterly",
            "default_tax_code": "sales.ON.standard",
            "price": "150",
        },
        content_type="application/json",
    ).json()
    assert created["default_tax_code"] == "sales.out_of_scope"
    assert created["warnings"] == ["practice.service.not_registered"]
    with org_context(books):  # registers for GST/HST: real sales codes are accepted
        TaxRegistration(
            organisation=books, type="rt", number="123456782RT0001", effective_from=D(2026, 1, 1)
        ).save()
    assert catalogue.check_tax_code(firm, "sales.ON.standard").key == "sales.ON.standard"
    assert catalogue.check_tax_code(firm, "sales.ON.standard").warning == ""


def test_another_practice_gets_404(clock: dict[str, dt.date]) -> None:
    firm = practice("Lakeview CPA")
    svc = _service(firm).service
    rival_admin = user("boss@rival.ca")
    practice("Rival LLP", rival_admin)
    browser = Client()
    browser.force_login(rival_admin)
    for path in ("", "/prices", "/history"):
        assert browser.get(f"/api/v1/practice/services/{svc.public_id}{path}").status_code == 404

"""Shared helpers for the practice-management tests (O-01, O-02)."""

from __future__ import annotations

from typing import Any

from numo9.practice.models import Service
from numo9.tenancy.context import practice_context
from numo9.tenancy.models import Practice


def service(practice: Practice, name: str = "Monthly bookkeeping", **fields: Any) -> Service:
    """A saved service (no price) — the model only, without the catalogue service's checks."""
    values: dict[str, Any] = {
        "code": fields.pop("code", name[:3].upper() + "-" + str(Service._base_manager.count() + 1)),
        "billing_type": "monthly",
        "default_tax_code": "sales.ON.standard",
    }
    values.update(fields)
    row = Service(practice=practice, name=name, **values)
    with practice_context(practice):
        row.full_clean(exclude=["practice", "created_by"])
        row.save()
    return row


def registered_books(firm: Practice, name: str = "Lakeview CPA (books)", *, rt: bool = True) -> Any:
    """The practice's billing organisation (served by it), GST/HST-registered when ``rt``."""
    import datetime as dt

    from numo9.orgsettings.models import TaxRegistration
    from numo9.practice.settings import set_billing_organisation
    from numo9.tenancy.context import org_context
    from tests.workspace_helpers import client_org

    books = client_org(firm, name)
    if rt:
        with org_context(books):
            TaxRegistration(
                organisation=books,
                type="rt",
                number="123456782RT0001",
                effective_from=dt.date(2020, 1, 1),
            ).save()
    set_billing_organisation(firm, books)
    return books

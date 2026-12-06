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


class EngagementWorld:
    """Lakeview CPA (admin Olivia, accountant Sam assigned to Maple & Pine, accountant Kim not
    assigned), its billing organisation (GST/HST-registered), the client Maple & Pine Supply Co.
    (owner Ana), an unassigned client Érable Bakery and two services with prices from
    2026-01-01: Monthly bookkeeping 350.00 / month and T2 year-end package 1,850.00."""

    def __init__(self) -> None:
        import datetime as dt

        from numo9.practice import catalogue
        from numo9.tenancy.models import OrganisationMember, OrganisationRole, PracticeRole
        from tests.workspace_helpers import client_org, member, practice, user

        self.admin_user = user("oa@lakeview.ca", "Olivia Admin")
        self.firm = practice("Lakeview CPA", self.admin_user)
        self.books = registered_books(self.firm)
        self.sam = user("sam@lakeview.ca", "Sam Patel")
        self.sam_member = member(self.firm, self.sam, PracticeRole.ACCOUNTANT)
        self.kim = user("kim@lakeview.ca", "Kim Lee")
        self.kim_member = member(self.firm, self.kim, PracticeRole.ACCOUNTANT)
        self.ana = user("ana@mapleandpine.ca", "Ana Owner")
        self.maple = client_org(
            self.firm, "Maple & Pine Supply Co.", staff=[self.sam_member], owner=self.ana
        )
        self.clerk = user("clerk@mapleandpine.ca", "Cal Clerk")
        OrganisationMember.objects.create(
            organisation=self.maple, user=self.clerk, role=OrganisationRole.SALES
        )
        self.erable = client_org(self.firm, "Érable Bakery Inc.")
        start = dt.date(2026, 1, 1)
        self.bookkeeping = catalogue.create_service(
            self.firm,
            name="Monthly bookkeeping",
            code="SVC-001",
            billing_type="monthly",
            default_tax_code="sales.ON.standard",
            price="350.00",
            price_from=start,
            deliverables=[
                {"key": "statements", "label": "Bank statements", "kind": "document"},
                {"key": "reconcile", "label": "Reconcile", "kind": "task", "due_offset_days": 10},
            ],
        ).service
        self.year_end = catalogue.create_service(
            self.firm,
            name="T2 year-end package",
            code="SVC-002",
            billing_type="one_off",
            default_tax_code="sales.ON.standard",
            price="1850.00",
            price_from=start,
        ).service

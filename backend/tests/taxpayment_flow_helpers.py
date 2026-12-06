"""An organisation ready to pay taxes (G-09 flow tests): chart, chequing, an owner with a
tax-payment limit, the stub route (pending outcome) and a filed GST period of 1,234.56."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context


def ready(name: str = "Maple & Pine Supply Co.", *, route_kind: str = "provider") -> dict[str, Any]:
    from numo9.accounts.models import User
    from numo9.rbac.models import ApprovalLimit
    from numo9.taxpayments.obligations import refresh
    from numo9.taxproviders.models import StubSettings
    from numo9.tenancy.models import OrganisationMember
    from tests.loan_posting_helpers import chequing
    from tests.payroll_run_helpers import chart_org
    from tests.taxpayment_helpers import D, period, registration, tax_return
    from tests.taxprovider_helpers import route

    org = chart_org(name)
    bank = chequing(org)
    owner = User.objects.create_user(f"owner-{org.pk}@maple.ca", name="Omar Haddad")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    with org_context(org):
        ApprovalLimit.objects.create(
            organisation=org, user=owner, doc_type="tax_payment", max_amount=Decimal("9000")
        )
        StubSettings.objects.update_or_create(
            organisation=org, defaults={"forced_outcome": "pending"}
        )
    if route_kind == "provider":
        route(org, "provider", "stub", source_account=bank)
    elif route_kind == "assisted":
        route(org, "assisted_only", source_account=bank)
    rt = registration(org)
    tax_return(period(rt, D(2026, 8, 15)), {"113C": "1234.56"}, "filed")
    [obl] = refresh(org, ["sales_tax"])
    return {"org": org, "bank": bank, "owner": owner, "obl": obl, "rt": rt}

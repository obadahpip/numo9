"""Helpers for the fixed-asset tests (I-01): an organisation with the Canadian chart, its
template accounts by code, asset types."""

from __future__ import annotations

from typing import Any

from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def org_with_chart(name: str = "Maple & Pine Supply Co.", province: str = "ON") -> Organisation:
    """A fresh organisation whose chart is the ``ca_v1`` template (C-01) for ``province``."""
    from numo9.ledger.template import load_template

    org = Organisation.objects.create(name=name)
    with org_context(org):
        load_template(org, province)
    return org


def account(org: Organisation, code: str) -> Account:
    """The organisation's account created from template row ``code`` (``1620``)."""
    found: Account = Account._base_manager.get(organisation=org, template_ref=f"ca_v1:{code}")
    return found


def asset_type(
    org: Organisation,
    name: str = "Shop fittings",
    *,
    cost: str = "1620",
    accum: str = "1621",
    expense: str = "6500",
    **values: Any,
) -> Any:
    from numo9.assets.models import AssetType

    defaults: dict[str, Any] = {
        "default_book_method": "sl",
        "default_useful_life_months": 60,
        "default_cca_class_no": "8",
        **values,
    }
    with org_context(org):
        row = AssetType(
            organisation=org,
            name=name,
            cost_account=account(org, cost) if cost else None,
            accum_dep_account=account(org, accum) if accum else None,
            dep_expense_account=account(org, expense) if expense else None,
            **defaults,
        )
        row.save()
    return row

"""Adjustment reasons (H-04-T04): the six system reasons every organisation has and the account
each posts against.

``ensure_reasons(organisation)`` seeds the missing system reasons (idempotent; called when the
organisation is first entitled to Inventory, by the reasons API and before an adjustment posts).
``reason_account(reason)`` — the account a reason posts against: its own, else the default of
its code: *Inventory adjustments* (a cost-of-sales account coded 5040 or named so, else cost of
goods sold, provisioned when missing) for count, damage, expiry, write-down and other; the
*Conversion balances suspense* account (opening balances, C-05) for opening stock, else
*Inventory adjustments*.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction

from numo9.tenancy.context import org_context

from .models import AdjustmentReason, ReasonCode

#: Seed order (the picker's order).
SYSTEM_REASONS: tuple[str, ...] = (
    ReasonCode.COUNT,
    ReasonCode.DAMAGE,
    ReasonCode.EXPIRY,
    ReasonCode.WRITE_DOWN,
    ReasonCode.OPENING,
    ReasonCode.OTHER,
)
#: English names stored on the rows (shown translated through ``ReasonCode``).
_NAMES: dict[str, str] = {
    ReasonCode.COUNT: "Stock count",
    ReasonCode.DAMAGE: "Damage",
    ReasonCode.EXPIRY: "Expiry",
    ReasonCode.WRITE_DOWN: "Write-down",
    ReasonCode.OPENING: "Opening stock",
    ReasonCode.OTHER: "Other",
}


def adjustments_account(organisation: Any, *, create: bool = False) -> Any:
    """Inventory adjustments (5040 or by name), else cost of goods sold."""
    from numo9.items.provisioning import _accounts, find_cogs
    from numo9.ledger.models import AccountSubtype

    candidates = list(_accounts(organisation).filter(subtype=AccountSubtype.COST_OF_SALES))
    for account in candidates:
        if account.code == "5040" or account.name_in("en-ca").strip().lower() == (
            "inventory adjustments"
        ):
            return account
    found = find_cogs(organisation)
    if found is None and create:
        from numo9.items.provisioning import apply

        found = apply(organisation)["cogs"]
    return found


def opening_account(organisation: Any) -> Any:
    from numo9.ledger.models import Account, SystemRole

    return (
        Account._base_manager.filter(
            organisation_id=organisation.pk,
            system_role=SystemRole.SUSPENSE_CONVERSION,
            deleted_at__isnull=True,
            status="active",
        ).first()
        or None
    )


def default_account(organisation: Any, code: str, *, create: bool = False) -> Any:
    if code == ReasonCode.OPENING:
        found = opening_account(organisation)
        if found is not None:
            return found
    return adjustments_account(organisation, create=create)


@transaction.atomic
def ensure_reasons(organisation: Any) -> list[AdjustmentReason]:
    """Seed the missing system reasons with their default accounts; returns every live reason."""
    with org_context(organisation):
        rows = AdjustmentReason._base_manager.filter(
            organisation_id=organisation.pk, deleted_at__isnull=True
        )
        have = set(rows.values_list("code", flat=True))
        # A platform insert (not audited, like the default location): part of turning Inventory
        # on, not someone's change.
        AdjustmentReason._base_manager.bulk_create(
            [
                AdjustmentReason(
                    organisation=organisation,
                    code=code,
                    name=_NAMES[code],
                    account=default_account(organisation, code),
                    is_system=True,
                    position=position,
                )
                for position, code in enumerate(SYSTEM_REASONS)
                if code not in have
            ]
        )
        return list(rows.order_by("position", "code"))


def reason_account(reason: AdjustmentReason) -> Any:
    if reason.account_id is not None:
        return reason.account
    return default_account(reason.organisation, reason.code, create=True)

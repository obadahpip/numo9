"""Inventory account provisioning (H-01-T08): the first tracked item works without CoA setup.

Xero disables "Track inventory" until the chart has an Inventory-type account (gap #18). Numo9
instead looks for the two accounts a tracked item needs and, when one is missing, proposes it:

- **Inventory** — the account with the ``inventory`` system role, else the first active
  Inventory-type asset; proposed as *1500 Inventory* (GIFI 1121), with the system role;
- **Cost of goods sold** — the active cost-of-sales account named "Cost of goods sold", else
  code 5000 when it is a cost-of-sales account, else the first active cost-of-sales account;
  proposed as *5000 Cost of goods sold* (GIFI 8320 — the card names 8518, but 8518 "Cost of sales"
  is a total line the CRA list refuses on an account; 8320 is what the template chart uses).

``preview(organisation)`` changes nothing and returns what would be used or created (the item
editor's "account auto-create" card); ``apply(organisation, actor=…)`` creates the missing
accounts in one transaction, audited as ``inventory.accounts.provisioned``, and returns both
accounts. A second tracked item finds them and creates nothing. A proposed code already taken
moves to the next free number (1501, 1502…).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

INVENTORY = "inventory"
COGS = "cogs"


@dataclass(frozen=True)
class Proposal:
    """One of the two accounts: used as it is, or to be created."""

    role: str  # "inventory" or "cogs"
    action: str  # "existing" or "create"
    code: str
    name: str
    gifi: str
    account: Any = None  # the existing account

    def as_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "action": self.action,
            "code": self.code,
            "name": self.name,
            "gifi": self.gifi,
            "account": self.account.public_id.hex if self.account is not None else None,
        }


#: (role, default code, default name, GIFI, sub-type, system role)
DEFAULTS: dict[str, tuple[str, str, str, str, str]] = {
    INVENTORY: ("1500", "Inventory", "1121", "inventory", "inventory"),
    COGS: ("5000", "Cost of goods sold", "8320", "cost_of_sales", ""),
}


def _accounts(organisation: Any) -> Any:
    from numo9.ledger.models import Account, AccountStatus

    return Account._base_manager.filter(
        organisation_id=organisation.pk, deleted_at__isnull=True, status=AccountStatus.ACTIVE
    ).order_by("code")


def find_inventory(organisation: Any) -> Any:
    from numo9.ledger.models import AccountSubtype, SystemRole

    accounts = _accounts(organisation)
    return (
        accounts.filter(system_role=SystemRole.INVENTORY, subtype=AccountSubtype.INVENTORY).first()
        or accounts.filter(subtype=AccountSubtype.INVENTORY).first()
    )


def find_cogs(organisation: Any) -> Any:
    from numo9.ledger.models import AccountSubtype

    candidates = list(_accounts(organisation).filter(subtype=AccountSubtype.COST_OF_SALES))
    for account in candidates:
        if account.name_in("en-ca").strip().lower() == "cost of goods sold":
            return account
    for account in candidates:
        if account.code == "5000":
            return account
    return candidates[0] if candidates else None


def _free_code(organisation: Any, code: str) -> str:
    from numo9.ledger.models import Account

    taken = {
        c.lower()
        for c in Account._base_manager.filter(organisation_id=organisation.pk).values_list(
            "code", flat=True
        )
    }
    while code.lower() in taken:
        code = str(int(code) + 1).zfill(len(code))
    return code


def _proposal(organisation: Any, role: str, found: Any) -> Proposal:
    code, name, gifi, _subtype, _system = DEFAULTS[role]
    if found is not None:
        return Proposal(
            role=role,
            action="existing",
            code=found.code,
            name=found.name_in("en-ca"),
            gifi=found.gifi_id or "",
            account=found,
        )
    label = _("Inventory") if role == INVENTORY else _("Cost of goods sold")
    return Proposal(
        role=role, action="create", code=_free_code(organisation, code), name=str(label), gifi=gifi
    )


def preview(organisation: Any) -> dict[str, Proposal]:
    """What a tracked item would use, without changing anything."""
    with org_context(organisation):
        return {
            INVENTORY: _proposal(organisation, INVENTORY, find_inventory(organisation)),
            COGS: _proposal(organisation, COGS, find_cogs(organisation)),
        }


def needs_confirmation(organisation: Any) -> bool:
    """True while an account would still be created (the editor shows the preview card)."""
    return any(p.action == "create" for p in preview(organisation).values())


def apply(organisation: Any, *, actor: Any = None) -> dict[str, Any]:
    """Create the missing accounts (audited) and return ``{"inventory": …, "cogs": …}``."""
    from numo9.audit.service import record
    from numo9.ledger.models import Account
    from numo9.ledger.renumber import acting_as

    with org_context(organisation), acting_as(actor), transaction.atomic():
        proposals = preview(organisation)
        accounts: dict[str, Any] = {}
        created: list[Proposal] = []
        for role, proposal in proposals.items():
            if proposal.action == "existing":
                accounts[role] = proposal.account
                continue
            _code, _name, gifi, subtype, system_role = DEFAULTS[role]
            if (
                system_role
                and Account._base_manager.filter(
                    organisation_id=organisation.pk, system_role=system_role
                ).exists()
            ):
                system_role = ""  # an archived account keeps the role: the new one goes without
            account = Account(
                organisation=organisation,
                code=proposal.code,
                name_i18n={"en-ca": proposal.name},
                subtype=subtype,
                system_role=system_role,
                gifi_id=gifi,
            )
            account.created_by = actor if getattr(actor, "is_authenticated", False) else None
            account.save()
            accounts[role] = account
            created.append(proposal)
        if created:
            record(
                "inventory.accounts.provisioned",
                organisation=organisation,
                object_type="ledger.Account",
                object_label=", ".join(f"{p.code} {p.name}" for p in created),
                meta={
                    "created": [{"role": p.role, "code": p.code, "gifi": p.gifi} for p in created]
                },
                actor=actor,
            )
        return accounts

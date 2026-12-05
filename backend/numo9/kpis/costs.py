"""Cost-account mapping service (H-13-T07): which accounts are fixed and variable costs.

``cost_mapping(organisation)`` → the mapping (``fixed`` / ``variable`` rows: an account — code,
name, its sub-accounts' count — or an account group by sub-type), the **choices** (active expense
accounts; the expense sub-types an account group may name) and the last change from the audit log.

``save_cost_mapping(organisation, data, user)`` replaces the mapping with ``{"fixed": [entry …],
"variable": [entry …]}`` where an entry is ``{"account": "<public id>"}`` or ``{"subtype":
"amortisation"}``. Rules (``CostMappingInvalid`` with an error per entry, ``fixed.0``…; nothing
saved): the account exists in the organisation, is an **expense** account and active; the
sub-type is one of ``models.COST_SUBTYPES``; an account or sub-type appears once — fixed **or**
variable, never both. Unchanged rows are kept, removed rows soft-deleted and new rows created in
one transaction; each row's save is audited (``kpis.kpicostaccount.*``).
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import COST_SUBTYPES, CostKind, KpiCostAccount

KINDS = (CostKind.FIXED, CostKind.VARIABLE)


class CostMappingInvalid(ValueError):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def _subtype_label(subtype: str) -> str:
    from numo9.ledger.models import AccountSubtype

    return str(AccountSubtype(subtype).label)


def _account_ref(account: Any, children: dict[int, int]) -> dict[str, Any]:
    return {
        "id": str(account.public_id),
        "code": account.code,
        "name": account.name,
        "subtype": account.subtype,
        "sub_accounts": children.get(account.pk, 0),
    }


def _last_change(organisation: Any) -> dict[str, Any] | None:
    from numo9.audit.models import AuditEvent

    event = (
        AuditEvent.objects.filter(
            organisation=organisation, action__startswith="kpis.kpicostaccount."
        )
        .order_by("-created_at")
        .first()
    )
    return {"at": event.created_at.isoformat(), "by": event.actor_label} if event else None


def cost_mapping(organisation: Any) -> dict[str, Any]:
    from numo9.ledger.models import Account, AccountStatus

    with org_context(organisation):
        accounts = list(Account.objects.filter(deleted_at__isnull=True).order_by("code"))
        children: dict[int, int] = {}
        for account in accounts:
            if account.parent_id is not None:
                children[account.parent_id] = children.get(account.parent_id, 0) + 1
        rows = KpiCostAccount.objects.filter(deleted_at__isnull=True).select_related("account")
        mapping: dict[str, list[dict[str, Any]]] = {kind: [] for kind in KINDS}
        for row in rows:
            entry: dict[str, Any] = {"id": str(row.public_id)}
            if row.account is not None:
                label = f"{row.account.code} · {row.account.name}"
                ref = _account_ref(row.account, children)
                entry.update(type="account", account=ref, subtype="", label=label)
            else:
                entry.update(type="group", account=None, subtype=row.subtype,
                             label=_subtype_label(row.subtype))  # fmt: skip
            mapping[row.kind].append(entry)
        return {
            **mapping,
            "choices": {
                "accounts": [
                    _account_ref(a, children)
                    for a in accounts
                    if a.type == "expense" and a.status == AccountStatus.ACTIVE
                ],
                "groups": [{"subtype": s, "label": _subtype_label(s)} for s in COST_SUBTYPES],
            },
            "last_change": _last_change(organisation),
        }


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def _parse(organisation: Any, data: Any) -> dict[str, list[tuple[Any, str]]]:
    """``{kind: [(account | None, subtype)]}`` of the request, or ``CostMappingInvalid``."""
    from numo9.ledger.models import Account, AccountStatus

    errors: dict[str, str] = {}
    wanted: dict[str, list[tuple[Any, str]]] = {kind: [] for kind in KINDS}
    seen: dict[Any, str] = {}
    if not isinstance(data, dict):
        raise CostMappingInvalid({"": _("Send the fixed and variable cost lists.")})
    for kind in KINDS:
        entries = data.get(kind, [])
        if not isinstance(entries, list):
            errors[kind] = _("Send a list.")
            continue
        for index, entry in enumerate(entries):
            field = f"{kind}.{index}"
            entry = entry if isinstance(entry, dict) else {}
            if entry.get("account"):
                public_id = _uuid(entry["account"])
                account = (
                    Account.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
                    if public_id is not None
                    else None
                )
                if account is None:
                    errors[field] = _("There's no account with this id in this organisation.")
                    continue
                if account.type != "expense":
                    errors[field] = _("%(account)s isn't an expense account.") % {
                        "account": f"{account.code} {account.name}"
                    }
                    continue
                if account.status != AccountStatus.ACTIVE:
                    errors[field] = _("%(account)s is archived.") % {"account": account.code}
                    continue
                token: Any = account.pk
                item: tuple[Any, str] = (account, "")
                label = f"{account.code} {account.name}"
            elif entry.get("subtype") in COST_SUBTYPES:
                token = entry["subtype"]
                item = (None, entry["subtype"])
                label = _subtype_label(entry["subtype"])
            else:
                errors[field] = _("Choose an expense account or an account group.")
                continue
            if token in seen:
                errors[field] = (
                    _("%(item)s is already a fixed cost.")
                    if seen[token] == CostKind.FIXED
                    else _("%(item)s is already a variable cost.")
                ) % {"item": label}
                continue
            seen[token] = kind
            wanted[kind].append(item)
    if errors:
        raise CostMappingInvalid(errors)
    return wanted


def save_cost_mapping(organisation: Any, data: Any, user: Any = None) -> dict[str, Any]:
    with org_context(organisation), transaction.atomic():
        wanted = _parse(organisation, data)
        live = list(
            KpiCostAccount.objects.select_for_update()
            .filter(deleted_at__isnull=True)
            .order_by("pk")
        )
        keep: set[int] = set()
        for kind, items in wanted.items():
            for account, subtype in items:
                found = next(
                    (
                        row
                        for row in live
                        if row.kind == kind
                        and row.account_id == (account.pk if account else None)
                        and row.subtype == subtype
                    ),
                    None,
                )
                if found is not None:
                    keep.add(found.pk)
        for row in live:
            if row.pk not in keep:
                row.soft_delete()
        for kind, items in wanted.items():
            for account, subtype in items:
                if any(
                    row.pk in keep
                    and row.kind == kind
                    and row.account_id == (account.pk if account else None)
                    and row.subtype == subtype
                    for row in live
                ):
                    continue
                KpiCostAccount(
                    organisation=organisation,
                    kind=kind,
                    account=account,
                    subtype=subtype,
                    created_by=user if getattr(user, "is_authenticated", False) else None,
                ).save()
    return cost_mapping(organisation)

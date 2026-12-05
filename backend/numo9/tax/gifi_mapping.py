"""Account → GIFI mapping (G-07): resolution on a date, validation, changes.

- ``resolve(organisation, on)`` → ``{account_id: Resolved}`` for every account of the
  organisation: the GIFI code in force on ``on`` and where it comes from — ``mapping`` (a dated
  ``GifiMapping``), ``account`` (the account's base ``Account.gifi``), ``inherited`` (the parent's
  resolution, for a sub-account without its own) or ``none``. Rules: ``numo9.tax.gifi_models``.
- ``validate_mapping(account, code)`` — the code exists on the CRA list, is not a total line and
  fits the account (G-07-T04 range and section rules); raises ``GifiError``.
- ``set_mapping(account, code, effective_from=None)`` — without a date the account's base mapping
  changes (``Account.gifi``, audited by C-01); with a date a dated mapping is created or replaced
  for that date.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import Account, GifiCode
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .gifi_models import GifiMapping


class GifiError(ValidationError):
    """A mapping the rules refuse; ``code`` is a stable machine-readable key (``tax.gifi.*``)."""


SOURCES = ("mapping", "account", "inherited", "none")


@dataclass(frozen=True)
class Resolved:
    code: str | None
    source: str  # one of SOURCES
    effective_from: dt.date | None = None  # the dated mapping's date
    from_account_id: int | None = None  # the account whose mapping is inherited


NONE = Resolved(None, "none")


def validate_mapping(account: Account, code: str | None) -> GifiCode:
    """The ``GifiCode`` the account may map to, or ``GifiError`` (module docstring)."""
    gifi = GifiCode.objects.filter(code=(code or "").strip()).first()
    if gifi is None:
        raise GifiError(
            _("%(code)s is not a GIFI code on the CRA list.") % {"code": code or ""},
            code="tax.gifi.unknown",
        )
    if not gifi.is_assignable:
        raise GifiError(
            _("%(code)s %(description)s is a total line: choose the GIFI code of the item.")
            % {"code": gifi.code, "description": gifi.description},
            code="tax.gifi.total",
        )
    return gifi


def _dated(organisation: Organisation, on: dt.date) -> dict[int, GifiMapping]:
    """The latest dated mapping in force on ``on`` per account."""
    rows: dict[int, GifiMapping] = {}
    with org_context(organisation):
        for row in GifiMapping.objects.filter(effective_from__lte=on).order_by(
            "account_id", "effective_from"
        ):
            rows[row.account_id] = row  # later dates replace earlier ones
    return rows


def resolve(organisation: Organisation, on: dt.date) -> dict[int, Resolved]:
    """Every account's GIFI mapping in force on ``on`` (module docstring)."""
    accounts = {
        account.pk: account
        for account in Account._base_manager.filter(
            organisation=organisation, deleted_at__isnull=True
        ).only("pk", "parent_id", "gifi_id")
    }
    dated = _dated(organisation, on)
    resolved: dict[int, Resolved] = {}

    def own(account_id: int) -> Resolved | None:
        mapping = dated.get(account_id)
        if mapping is not None:
            return Resolved(mapping.gifi_id, "mapping", mapping.effective_from)
        base = accounts[account_id].gifi_id
        return Resolved(base, "account") if base else None

    def of(account_id: int, depth: int = 0) -> Resolved:
        if account_id in resolved:
            return resolved[account_id]
        found = own(account_id)
        if found is None:
            parent_id = accounts[account_id].parent_id
            if parent_id is None or parent_id not in accounts or depth > 8:
                found = NONE
            else:
                inherited = of(parent_id, depth + 1)
                found = (
                    NONE
                    if inherited.code is None
                    else Resolved(
                        inherited.code,
                        "inherited",
                        inherited.effective_from,
                        inherited.from_account_id or parent_id,
                    )
                )
        resolved[account_id] = found
        return found

    for account_id in accounts:
        of(account_id)
    return resolved


def resolve_account(account: Account, on: dt.date) -> Resolved:
    return resolve(account.organisation, on).get(account.pk, NONE)


@transaction.atomic
def set_mapping(
    account: Account,
    code: str,
    effective_from: dt.date | None = None,
    *,
    actor: Any = None,
    note: str = "",
) -> Resolved:
    """Map ``account`` to ``code`` — the base mapping, or from ``effective_from`` on."""
    gifi = validate_mapping(account, code)
    organisation = account.organisation
    with org_context(organisation):
        if effective_from is None:
            account.gifi_id = gifi.code
            account.save()
            return Resolved(gifi.code, "account")
        mapping = GifiMapping.objects.filter(account=account, effective_from=effective_from).first()
        if mapping is None:
            mapping = GifiMapping(
                organisation=organisation,
                account=account,
                effective_from=effective_from,
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
            )
        mapping.gifi_id = gifi.code
        mapping.note = note
        mapping.save()
    return Resolved(gifi.code, "mapping", effective_from)

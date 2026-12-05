"""Account → GIFI mapping (G-07): resolution on a date, validation, changes.

- ``resolve(organisation, on)`` → ``{account_id: Resolved}`` for every account of the
  organisation: the GIFI code in force on ``on`` and where it comes from — ``mapping`` (a dated
  ``GifiMapping``), ``account`` (the account's base ``Account.gifi``), ``inherited`` (the parent's
  resolution, for a sub-account without its own) or ``none``. Rules: ``numo9.tax.gifi_models``.
- ``validate_mapping(account, code)`` — the code exists on the CRA list, is not a total line and
  fits the account (G-07-T04): a balance-sheet account (asset, liability, equity) maps into the
  balance-sheet range 1000–3849, an income-statement account (revenue, expense) into 7000–9999
  (other comprehensive income 7000–7020 and the income statement 8000–9999): "Revenue mapped to
  1000" is refused (``tax.gifi.range``); inside its range the code's section must fit the type
  (``TYPE_GIFI_SECTIONS``: a liability can't map to an equity line, ``tax.gifi.section``);
  raises ``GifiError``.
- ``unmapped(organisation, on)`` — active accounts without a mapping on ``on`` (the mapper's
  "Unmapped: n" badge, gap-30); ``blockers(organisation, year_end)`` — the accounts that stop an
  export: every account with a tax-book figure for the year (``gifi_figures``) whose mapping is
  missing (``unmapped``) or no longer valid (``invalid``: a retired code, a code that no longer
  fits).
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

from numo9.ledger.models import TYPE_GIFI_SECTIONS, Account, AccountType, GifiCode, GifiSection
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


#: (first, last) GIFI code an account of each statement may map to.
BALANCE_SHEET_RANGE = (1000, 3849)
INCOME_STATEMENT_RANGE = (7000, 9999)
BALANCE_SHEET_TYPES = frozenset({AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY})


def range_of(account_type: str) -> tuple[int, int]:
    return BALANCE_SHEET_RANGE if account_type in BALANCE_SHEET_TYPES else INCOME_STATEMENT_RANGE


def fit_error(account: Account, gifi: GifiCode) -> GifiError | None:
    """Why ``gifi`` doesn't fit ``account`` (range, then section), or None."""
    first, last = range_of(account.type)
    if not first <= int(gifi.code) <= last:
        if account.type in BALANCE_SHEET_TYPES:
            message = _(
                "%(code)s is an income-statement code: a balance-sheet account maps to a GIFI "
                "code from 1000 to 3849."
            )
        else:
            message = _(
                "%(code)s is a balance-sheet code: a revenue or expense account maps to a GIFI "
                "code from 8000 to 9999 (7000–7020 for other comprehensive income)."
            )
        return GifiError(message % {"code": gifi.code}, code="tax.gifi.range")
    if gifi.section not in TYPE_GIFI_SECTIONS[account.type]:
        return GifiError(
            _("GIFI %(code)s is in %(section)s: it doesn't fit a %(type)s account.")
            % {
                "code": gifi.code,
                "section": GifiSection(gifi.section).label,
                "type": AccountType(account.type).label.lower(),
            },
            code="tax.gifi.section",
        )
    return None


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
    error = fit_error(account, gifi)
    if error is not None:
        raise error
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


# ---- unmapped accounts and export blockers (G-07-T04) ------------------------------------------


@dataclass(frozen=True)
class Blocker:
    account: Account
    reason: str  # "unmapped" or "invalid"
    amount: Any  # the tax-book figure (debit − credit)
    gifi: str | None = None
    detail: str = ""


def unmapped(organisation: Organisation, on: dt.date) -> list[Account]:
    """Active accounts with no GIFI mapping on ``on``, in code order."""
    resolved = resolve(organisation, on)
    accounts = Account._base_manager.filter(
        organisation=organisation, deleted_at__isnull=True, status="active"
    ).order_by("code")
    return [account for account in accounts if resolved.get(account.pk, NONE).code is None]


def blockers(organisation: Organisation, year_end: dt.date) -> list[Blocker]:
    """Accounts with a tax-book figure for the year whose mapping is missing or invalid."""
    from .gifi_figures import figures

    data = figures(organisation, year_end)
    resolved = resolve(organisation, year_end)
    codes = {row.code: row for row in GifiCode.objects.all()}
    found: list[Blocker] = []
    for account_id, amount in data.amounts.items():
        account = data.accounts[account_id]
        mapping = resolved.get(account_id, NONE)
        if mapping.code is None:
            found.append(Blocker(account, "unmapped", amount))
            continue
        gifi = codes.get(mapping.code)
        error: GifiError | None
        if gifi is None or not gifi.is_assignable:
            error = GifiError(
                _("%(code)s can't be used: it is a total line or no longer on the CRA list.")
                % {"code": mapping.code},
                code="tax.gifi.total",
            )
        else:
            error = fit_error(account, gifi)
        if error is not None:
            found.append(Blocker(account, "invalid", amount, mapping.code, error.messages[0]))
    return sorted(found, key=lambda item: (item.account.code.casefold(), item.account.pk))

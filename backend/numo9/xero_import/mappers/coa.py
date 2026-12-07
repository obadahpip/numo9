"""Chart-of-accounts mapper (T-01-T15): Xero account type → Numo9 type and sub-type, code
normalisation, archived accounts, Xero's system accounts.

**Type table** (``TYPE_TABLE``) — every Xero type has a Numo9 type and sub-type; a few names
refine it within the same family: "Accum. Amort." / "Accumulated Depreciation" on an asset →
accumulated amortization (contra asset); equity named shares / capital stock → share capital,
dividends → dividends, retained earnings → retained earnings; income taxes on an expense type →
income tax. Nothing is left unmapped: a type Xero adds later falls back by its family.

**Codes** — trimmed, inner spaces removed, upper-case, ≤ 10 characters (C-01 limit).

**Archived** — an archived account with a balance is imported **active** and archived after
the import (``archive_after_import``) so its balance can be brought in; one without a balance is
imported archived.

**System accounts** (``SYSTEM_ACCOUNTS``) — Xero's 610, 800, 801, 803, 820, 840, 860, 877 and
960 take Numo9's system roles: accounts receivable, accounts payable, unpaid expense claims,
wages payable, GST/HST payable (820 is split by T-01-T17), conversion suspense (840 Historical
Adjustment — never a silent balancing line in Numo9: its balance is shown for a decision),
rounding, tracking transfers (no Numo9 role: a plain current liability, usually zero) and
retained earnings.

``map_chart(rows)`` returns one ``AccountMapping`` per row; ``propose_accounts(batch)`` writes
one ``account`` decision per Xero code (T-01-T07) with the retype, renumber and pair proposals
of T-01-T16.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import AccountSubtype as S
from numo9.ledger.models import AccountType as AT
from numo9.ledger.models import SystemRole as R

from ..decisions import propose
from ..models import DecisionKind, ExportType, ImportBatch
from .base import parsed_rows

ZERO = Decimal("0")

#: Xero type → (Numo9 type, sub-type).
TYPE_TABLE: dict[str, tuple[str, str]] = {
    "bank": (AT.ASSET, S.BANK),
    "current_asset": (AT.ASSET, S.CURRENT_ASSET),
    "fixed_asset": (AT.ASSET, S.FIXED_ASSET),
    "inventory": (AT.ASSET, S.INVENTORY),
    "non_current_asset": (AT.ASSET, S.NON_CURRENT_ASSET),
    "prepayment": (AT.ASSET, S.PREPAYMENT),
    "equity": (AT.EQUITY, S.OTHER_EQUITY),
    "depreciation": (AT.EXPENSE, S.AMORTISATION),
    "direct_costs": (AT.EXPENSE, S.COST_OF_SALES),
    "expense": (AT.EXPENSE, S.OPERATING_EXPENSE),
    "overhead": (AT.EXPENSE, S.OPERATING_EXPENSE),
    "current_liability": (AT.LIABILITY, S.CURRENT_LIABILITY),
    "liability": (AT.LIABILITY, S.CURRENT_LIABILITY),
    "non_current_liability": (AT.LIABILITY, S.NON_CURRENT_LIABILITY),
    "other_income": (AT.REVENUE, S.OTHER_INCOME),
    "revenue": (AT.REVENUE, S.REVENUE),
    "sales": (AT.REVENUE, S.REVENUE),
}

#: Xero system code → (Numo9 system role or "", sub-type it needs, what it is).
SYSTEM_ACCOUNTS: dict[str, tuple[str, str]] = {
    "610": (R.AR, S.CURRENT_ASSET),
    "800": (R.AP, S.CURRENT_LIABILITY),
    "801": (R.UNPAID_EXPENSE_CLAIMS, S.CURRENT_LIABILITY),
    "803": (R.WAGES_PAYABLE, S.PAYROLL_LIABILITY),
    "820": (R.GST_HST_PAYABLE, S.SALES_TAX_CONTROL),
    "840": (R.SUSPENSE_CONVERSION, S.CURRENT_LIABILITY),
    "860": (R.ROUNDING, S.OTHER_EXPENSE),
    "877": ("", S.CURRENT_LIABILITY),
    "960": (R.RETAINED_EARNINGS, S.RETAINED_EARNINGS),
}
SYSTEM_TYPES: dict[str, str] = {
    S.CURRENT_ASSET: AT.ASSET,
    S.CURRENT_LIABILITY: AT.LIABILITY,
    S.PAYROLL_LIABILITY: AT.LIABILITY,
    S.SALES_TAX_CONTROL: AT.LIABILITY,
    S.OTHER_EXPENSE: AT.EXPENSE,
    S.RETAINED_EARNINGS: AT.EQUITY,
}

_ACCUMULATED = re.compile(r"\baccum(ulated|\.)?\s*(amort|depr)", re.IGNORECASE)
_SHARES = re.compile(r"\b(shares?|capital stock|share capital)\b", re.IGNORECASE)
_DIVIDENDS = re.compile(r"\bdividends?\s*(paid|declared)?\b", re.IGNORECASE)
_RETAINED = re.compile(r"\bretained earnings\b", re.IGNORECASE)
_INCOME_TAX = re.compile(r"\b(income tax(es)?|deferred income taxes?)\b", re.IGNORECASE)


def normalise_code(code: str) -> str:
    return re.sub(r"\s+", "", (code or "").strip()).upper()[:10]


@dataclass
class AccountMapping:
    xero_code: str
    code: str
    name: str
    xero_type: str
    type: str
    subtype: str
    system_role: str = ""
    status: str = "active"
    archive_after_import: bool = False
    balance: str = "0"
    reasons: list[str] = field(default_factory=list)
    source: dict[str, Any] = field(default_factory=dict)

    def as_suggestion(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("reasons")
        source = data.pop("source")
        data["proposals"] = source.get("proposals", [])  # T-01-T16 retype / renumber / pair
        data["pair_with"] = source.get("pair_with", "")
        return data


def _refine(xero_type: str, name: str, account_type: str, subtype: str) -> str:
    if account_type == AT.ASSET and _ACCUMULATED.search(name):
        return S.ACCUMULATED_AMORTISATION
    if account_type == AT.EQUITY:
        if _RETAINED.search(name):
            return S.RETAINED_EARNINGS
        if _DIVIDENDS.search(name) and "payable" not in name.casefold():
            return S.DIVIDENDS
        if _SHARES.search(name):
            return S.SHARE_CAPITAL
    if account_type == AT.EXPENSE and _INCOME_TAX.search(name):
        return S.INCOME_TAX
    return subtype


def map_account(row: Mapping[str, Any]) -> AccountMapping:
    xero_code = str(row.get("code", ""))
    name = str(row.get("name", ""))
    xero_type = str(row.get("type", ""))
    account_type, subtype = TYPE_TABLE.get(xero_type, (AT.ASSET, S.CURRENT_ASSET))
    subtype = _refine(xero_type, name, account_type, subtype)
    balance = Decimal(str(row.get("balance") or "0"))
    mapping = AccountMapping(
        xero_code=xero_code,
        code=normalise_code(xero_code),
        name=name,
        xero_type=xero_type,
        type=account_type,
        subtype=subtype,
        balance=format(balance, "f"),
        source={"file": row.get("_file", ""), "row": row.get("_row")},
    )
    mapping.reasons.append(
        _("Xero type %(xero)s is %(subtype)s in Numo9.")
        % {"xero": xero_type.replace("_", " "), "subtype": S(subtype).label}
    )
    system = SYSTEM_ACCOUNTS.get(mapping.code)
    if system is not None:
        role, needed = system
        mapping.system_role, mapping.subtype = role, needed
        mapping.type = SYSTEM_TYPES[needed]
        mapping.reasons.append(
            _("Xero system account %(code)s: %(role)s.")
            % {"code": mapping.code, "role": R(role).label if role else _("tracking transfers")}
        )
    if row.get("status") == "archived":
        if balance != ZERO:
            mapping.archive_after_import = True
            mapping.reasons.append(
                _(
                    "Archived in Xero with a balance of %(balance)s: imported active, archived "
                    "after the import."
                )
                % {"balance": format(balance, "f")}
            )
        else:
            mapping.status = "archived"
    return mapping


def map_chart(rows: Iterable[Mapping[str, Any]]) -> list[AccountMapping]:
    return [map_account(row) for row in rows]


def propose_accounts(batch: ImportBatch, rows: list[dict[str, Any]] | None = None) -> list[Any]:
    mappings = map_chart(
        rows if rows is not None else parsed_rows(batch, ExportType.CHART_OF_ACCOUNTS)
    )
    from .retype import apply_rules  # T-01-T16

    apply_rules(mappings)
    return [
        propose(batch, DecisionKind.ACCOUNT, m.xero_code, m.as_suggestion(), " ".join(m.reasons))
        for m in mappings
    ]

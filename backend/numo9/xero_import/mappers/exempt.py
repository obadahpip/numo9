"""Exempt on taxable accounts (T-01-T20, gap #45).

Xero's Canadian chart puts **every** account on "Tax Exempt (0%)" (142 on REFINED, teardown
§6.9), so a GST/HST registrant claims no input tax credits on ordinary purchases. Numo9's
template gives each kind of account its usual default — the home province's purchase code on
expenses and assets, the sales code on revenue, exempt on bank charges, interest and
insurance, nothing on balance-sheet, payroll and amortization accounts.

``exempt_accounts(mappings, rows, province)`` lists every account whose Xero tax code is exempt
with the **proposed default** and why: the tax kind of the closest Numo9 template row of the
same type family (C-01 ``coa_ca_v1``, the same name likeness as the GIFI engine, T-01-T18), else
the kind of its sub-type (``SUBTYPE_KINDS``); 50 % ITC on meals and entertainment.
``propose_defaults(batch, …)`` writes them as ``tax`` decisions ``account:<code>``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import AccountSubtype as S
from numo9.ledger.template import tax_key

from ..decisions import propose
from ..models import DecisionKind, ImportBatch
from .coa import AccountMapping
from .gifi import TEMPLATE_MIN, _best_template

SUBTYPE_KINDS: dict[str, str] = {
    S.OPERATING_EXPENSE: "purchase",
    S.COST_OF_SALES: "purchase",
    S.OTHER_EXPENSE: "purchase",
    S.FIXED_ASSET: "purchase",
    S.INTANGIBLE: "purchase",
    S.INVENTORY: "purchase",
    S.REVENUE: "sales",
    S.OTHER_INCOME: "sales",
}


@dataclass(frozen=True)
class ExemptAccount:
    xero_code: str
    code: str
    name: str
    xero_tax: str
    default: str  # tax-default key, "" = no tax on the account's lines
    rule: str  # template | subtype
    matched: str

    def as_suggestion(self) -> dict[str, Any]:
        return {"default": self.default, "xero_tax": self.xero_tax, "rule": self.rule}


def is_exempt(tax_code: str) -> bool:
    return "exempt" in (tax_code or "").casefold()


def kind_for(mapping: AccountMapping) -> tuple[str, str, str]:
    """(tax kind, rule, matched template row)."""
    best = _best_template(mapping)
    if best is not None and best[1] >= TEMPLATE_MIN:
        return best[0].tax, "template", best[0].name
    return SUBTYPE_KINDS.get(mapping.subtype, "none"), "subtype", ""


def exempt_accounts(
    mappings: Iterable[AccountMapping], rows: Iterable[Mapping[str, Any]], province: str
) -> list[ExemptAccount]:
    taxes = {str(r.get("code")): str(r.get("tax_code") or "") for r in rows}
    found = []
    for m in mappings:
        xero_tax = taxes.get(m.xero_code, "")
        if not is_exempt(xero_tax):
            continue
        kind, rule, matched = kind_for(m)
        if m.system_role:
            kind, rule, matched = "none", "subtype", ""
        found.append(
            ExemptAccount(
                m.xero_code, m.code, m.name, xero_tax, tax_key(kind, province), rule, matched
            )
        )
    return found


def reason_for(item: ExemptAccount) -> str:
    if not item.default:
        return _("No sales tax is charged on this kind of account: no default code.")
    if item.default.endswith("exempt"):
        return _("This kind of supply is exempt (e.g. bank charges, interest, insurance).")
    if item.rule == "template":
        return _(
            "On %(xero)s in Xero, so no input tax credit is claimed. Numo9's %(name)s account "
            "uses %(code)s."
        ) % {"xero": item.xero_tax, "name": item.matched, "code": item.default}
    return _("On %(xero)s in Xero, so no input tax credit is claimed: %(code)s is proposed.") % {
        "xero": item.xero_tax,
        "code": item.default,
    }


def propose_defaults(
    batch: ImportBatch,
    mappings: Iterable[AccountMapping],
    rows: Iterable[Mapping[str, Any]],
    province: str,
) -> list[Any]:
    return [
        propose(
            batch,
            DecisionKind.TAX,
            f"account:{item.xero_code}",
            item.as_suggestion(),
            reason_for(item),
        )
        for item in exempt_accounts(mappings, rows, province)
    ]

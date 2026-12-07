"""Splitting Xero's single 820 Sales Tax account (T-01-T17).

Xero keeps GST/HST collected, input tax credits, PST and QST in one control account (teardown
§5.4). Numo9 posts to five: GST/HST payable, GST/HST receivable (ITCs), PST payable, QST
payable, QST receivable (ITRs). The split is proposed from the organisation's own activity:

1. every Xero tax rate is read as **components** — from the tax rates list (component name, rate,
   non-recoverable flag) or, without it, from the rate's name ("BC GST/PST 12%");
2. every document line's tax amount is shared among its rate's components by their rates
   (sales lines add to the payables, bill lines to the receivables; credit notes reverse);
   non-recoverable PST / RST paid on purchases is part of the cost, never in 820;
3. the 820 balance at the conversion date is split in proportion to that activity, rounded to
   the cent with the largest remainders so the parts **add up exactly** to the balance (no
   activity: all of it to GST/HST payable, for the person to correct).

Liability sign: a credit (owing) is positive; ITCs reduce it. ``propose_split(batch)`` writes
the ``account`` decision ``820:split``.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import SystemRole as R

from ..decisions import propose
from ..models import DecisionKind, ExportType, ImportBatch
from .base import parsed_rows

CENT = Decimal("0.01")
ZERO = Decimal("0")
#: The roles of the split, in the order they are shown.
ROLES: tuple[str, ...] = (
    R.GST_HST_PAYABLE,
    R.ITC_RECEIVABLE,
    R.PST_PAYABLE,
    R.QST_PAYABLE,
    R.QST_ITR,
)


@dataclass(frozen=True)
class Component:
    kind: str  # gst | hst | pst | qst | other
    rate: Decimal
    non_recoverable: bool = False


def component_kind(label: str) -> str:
    text = label.casefold()
    for kind in ("hst", "qst", "gst"):
        if kind in text:
            return kind
    if "pst" in text or "rst" in text:
        return "pst"
    return "other"


def components_from_rates(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[Component]]:
    table: dict[str, list[Component]] = {}
    for row in rows:
        parts = []
        for n in (1, 2):
            label = row.get(f"component{n}")
            if not label:
                continue
            parts.append(
                Component(
                    component_kind(str(label)),
                    Decimal(str(row.get(f"component{n}_rate") or "0")),
                    bool(row.get(f"component{n}_non_recoverable")),
                )
            )
        table[str(row["name"]).casefold()] = parts
    return table


_RATE = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def components_from_name(name: str, *, purchase: bool) -> list[Component]:
    """Fallback when the tax rates list isn't uploaded: "QC GST/QST 14.975%" → GST 5 + QST."""
    text = name.casefold()
    found = _RATE.search(text)
    total = Decimal(found.group(1)) if found else ZERO
    if total == ZERO:
        return []
    if "hst" in text:
        return [Component("hst", total)]
    if "qst" in text:
        return [Component("gst", Decimal("5")), Component("qst", total - Decimal("5"))]
    if "pst" in text or "rst" in text:
        return [Component("gst", Decimal("5")), Component("pst", total - Decimal("5"), purchase)]
    return [Component("gst", total)]


def role_for(kind: str, *, purchase: bool, non_recoverable: bool) -> str | None:
    if purchase:
        if non_recoverable or kind == "pst":
            return None  # part of the cost: never in 820
        return {"gst": R.ITC_RECEIVABLE, "hst": R.ITC_RECEIVABLE, "qst": R.QST_ITR}.get(kind)
    return {
        "gst": R.GST_HST_PAYABLE,
        "hst": R.GST_HST_PAYABLE,
        "pst": R.PST_PAYABLE,
        "qst": R.QST_PAYABLE,
    }.get(kind)


@dataclass
class SalesTaxSplit:
    balance: Decimal
    activity: dict[str, Decimal]
    parts: dict[str, Decimal]
    excluded: Decimal = ZERO  # non-recoverable tax on purchases (cost, not 820)
    notes: list[str] = field(default_factory=list)

    def as_suggestion(self) -> dict[str, Any]:
        return {
            "split": True,
            "balance": format(self.balance, "f"),
            "parts": [
                {"role": role, "amount": format(self.parts.get(role, ZERO), "f")} for role in ROLES
            ],
            "activity": {r: format(v, "f") for r, v in self.activity.items()},
            "non_recoverable": format(self.excluded, "f"),
        }


def activity_of(
    lines: Iterable[Mapping[str, Any]], rates: Mapping[str, list[Component]]
) -> tuple[dict[str, Decimal], Decimal]:
    """Tax per role from document lines ``{side: sales|purchases, tax_type, tax_amount,
    document_type}`` (liability sign)."""
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    excluded = ZERO
    for line in lines:
        tax = Decimal(str(line.get("tax_amount") or "0"))
        if tax == ZERO:
            continue
        purchase = line.get("side") == "purchases"
        if line.get("document_type") == "credit_note":
            tax = -tax
        name = str(line.get("tax_type") or "")
        parts = rates.get(name.casefold()) or components_from_name(name, purchase=purchase)
        rate_total = sum((p.rate for p in parts), ZERO)
        if rate_total == ZERO:
            continue
        for part in parts:
            share = tax * part.rate / rate_total
            role = role_for(part.kind, purchase=purchase, non_recoverable=part.non_recoverable)
            if role is None:
                excluded += share
                continue
            totals[role] += -share if purchase else share
    return {r: v.quantize(CENT) for r, v in totals.items()}, excluded.quantize(CENT)


def allocate(balance: Decimal, weights: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """``balance`` shared by ``weights`` (signs kept), to the cent, summing exactly."""
    balance = balance.quantize(CENT)
    base = sum(weights.values(), ZERO)
    if not weights or base == ZERO:
        return {R.GST_HST_PAYABLE: balance}
    raw = {role: balance * w / base for role, w in weights.items()}
    parts = {role: v.quantize(CENT, rounding=ROUND_DOWN) for role, v in raw.items()}
    left = balance - sum(parts.values(), ZERO)
    step = CENT if left > 0 else -CENT
    order = sorted(raw, key=lambda r: abs(raw[r] - parts[r]), reverse=True)
    index = 0
    while left != ZERO and order:
        role = order[index % len(order)]
        parts[role] += step
        left -= step
        index += 1
    return parts


def split_sales_tax(
    rate_rows: Iterable[Mapping[str, Any]],
    lines: Iterable[Mapping[str, Any]],
    balance: Decimal,
) -> SalesTaxSplit:
    rates = components_from_rates(rate_rows)
    activity, excluded = activity_of(lines, rates)
    parts = allocate(balance, activity)
    split = SalesTaxSplit(balance.quantize(CENT), activity, parts, excluded)
    if not activity:
        split.notes.append(
            _("No tax activity found: the whole balance is proposed as GST/HST payable.")
        )
    return split


def document_lines(batch: ImportBatch) -> list[dict[str, Any]]:
    lines = [{**row, "side": "sales"} for row in parsed_rows(batch, ExportType.SALES_INVOICES)]
    lines += [{**row, "side": "purchases"} for row in parsed_rows(batch, ExportType.BILLS)]
    return lines


def balance_of_820(batch: ImportBatch) -> Decimal:
    """The 820 balance (liability sign): the trial balance's, else the chart's."""
    for row in parsed_rows(batch, ExportType.TRIAL_BALANCE):
        if str(row.get("account_code") or "") == "820" or "(820)" in str(row.get("account")):
            return Decimal(str(row.get("credit") or "0")) - Decimal(str(row.get("debit") or "0"))
    for row in parsed_rows(batch, ExportType.CHART_OF_ACCOUNTS):
        if str(row.get("code")) == "820":
            return -Decimal(str(row.get("balance") or "0"))  # Xero shows debit-positive balances
    return ZERO


def propose_split(batch: ImportBatch) -> Any:
    split = split_sales_tax(
        parsed_rows(batch, ExportType.TAX_RATES), document_lines(batch), balance_of_820(batch)
    )
    reason = _(
        "Xero keeps GST/HST, ITCs, PST and QST in one 820 Sales Tax account; Numo9 keeps each "
        "in its own account. The %(balance)s balance is split in proportion to the tax on your "
        "invoices and bills."
    ) % {"balance": format(split.balance, "f")}
    return propose(
        batch,
        DecisionKind.ACCOUNT,
        "820:split",
        split.as_suggestion(),
        " ".join([reason, *split.notes]),
    )

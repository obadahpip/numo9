"""Tax mapping (E-05-T09): the purchase tax code of a captured document — G-01 codes chosen by the
G-02 place-of-supply rules, then checked against the amounts printed.

1. **Place of supply** — ``tax.supply_context.build_context`` for a purchase on the document's
   date with the matched supplier (its addresses) and the account (its default comes first on
   purchases, gap-45); when the supplier has no province, the province printed in the document's
   address is used before the organisation's home province. ``tax.place_of_supply.resolve`` gives
   the code key (``purchase.ON.standard``…) and ``tax.resolver.code_for`` its version on the date.
2. **Amount check** — the code's tax on the subtotal (``tax.calculator.calculate``) is compared
   with the tax printed (Σ GST, HST, QST, PST):
   - equal within 2 cents → the code is confirmed (``check = "ok"``, confidence 0.97, High);
   - different → the purchase codes in force that day are tried (standard rates, zero-rated) and
     the one whose tax on the subtotal equals the printed tax is proposed (``check = "amount"``,
     0.90; a code of the document's province first): an Ontario receipt with 13 % → the HST purchase
     code even for a Quebec organisation;
   - none fits → the place-of-supply code stays, Low (``check = "mismatch"``, note
     ``tax_rate_mismatch``);
   - no subtotal or no tax printed → the place-of-supply code, Medium (``check = "unchecked"``).

The ``tax_code`` field's value is the code version's public id (what a bill line takes) and its
text the code's name; ``proposal.extra["tax"]`` keeps the key, where it came from and the check.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from django.utils import timezone

from numo9.tax.calculator import calculate
from numo9.tax.models import TaxCode, TaxCodeType, TaxSide
from numo9.tax.place_of_supply import PROVINCES, PURCHASE, SupplyAddress, resolve
from numo9.tax.resolver import TaxCodeExpired, TaxCodeUnknown, code_for, codes_available
from numo9.tax.supply_context import build_context

from .providers.base import Candidate

if TYPE_CHECKING:
    from .analysis import Proposal

TOLERANCE = Decimal("0.02")
OK, AMOUNT, MISMATCH, UNCHECKED = "ok", "amount", "mismatch", "unchecked"
CONFIDENCE = {OK: 0.97, AMOUNT: 0.90, MISMATCH: 0.40, UNCHECKED: 0.70}


def document_day(proposal: Proposal) -> dt.date:
    try:
        return dt.date.fromisoformat(proposal.value("date"))
    except ValueError:
        return timezone.localdate()


def printed_tax(proposal: Proposal) -> Decimal | None:
    values = [proposal.amount(name) for name in ("gst", "hst", "qst", "pst")]
    found = [v for v in values if v is not None]
    if found:
        return sum(found, Decimal("0"))
    return proposal.amount("tax_total")


def tax_on(code: TaxCode, subtotal: Decimal) -> Decimal:
    return calculate(code, subtotal).tax


def place_code(
    proposal: Proposal,
    organisation: Any,
    day: dt.date,
    *,
    supplier: Any = None,
    account: Any = None,
    hint: str = "",
) -> tuple[Any, TaxCode | None]:
    """The place-of-supply resolution and the code version (step 1); ``hint`` — the supplier's
    learned tax code (T12) — is the contact default the resolver starts from."""
    context = build_context(
        PURCHASE, day, organisation, contact=supplier, account=account, contact_default=hint
    )
    province = getattr(proposal.extra.get("province"), "value", "") or ""
    supplier_placed = any(a is not None and a.known for a in (context.ship_to, context.billing))
    if not supplier_placed and province in PROVINCES:
        context = replace(context, billing=SupplyAddress("CA", province))
    resolution = resolve(context)
    if not resolution.code:
        return resolution, None
    try:
        return resolution, code_for(resolution.code, TaxSide.PURCHASE, day, organisation)
    except (TaxCodeExpired, TaxCodeUnknown):
        return resolution, None


def fitting_code(
    subtotal: Decimal, tax: Decimal, organisation: Any, day: dt.date, province: str
) -> TaxCode | None:
    """A purchase code in force on ``day`` whose tax on ``subtotal`` is ``tax`` (step 2)."""
    candidates = [
        code
        for code in codes_available(TaxSide.PURCHASE, day, organisation)
        if code.code.endswith(".standard") or code.type == TaxCodeType.ZERO_RATED
    ]
    fits = [c for c in candidates if abs(tax_on(c, subtotal) - tax) <= TOLERANCE]
    fits.sort(key=lambda c: (c.province != province, c.code))
    return fits[0] if fits else None


def map_tax(
    proposal: Proposal,
    organisation: Any,
    *,
    supplier: Any = None,
    account: Any = None,
    hint: str = "",
) -> dict[str, Any]:
    day = document_day(proposal)
    resolution, code = place_code(
        proposal, organisation, day, supplier=supplier, account=account, hint=hint
    )
    subtotal, tax = proposal.amount("subtotal"), printed_tax(proposal)
    check = UNCHECKED
    if code is not None and subtotal is not None and tax is not None and subtotal:
        if abs(tax_on(code, subtotal) - tax) <= TOLERANCE:
            check = OK
        else:
            province = getattr(proposal.extra.get("province"), "value", "") or resolution.province
            other = fitting_code(subtotal, tax, organisation, day, province)
            if other is not None:
                code, check = other, AMOUNT
            else:
                check = MISMATCH
                proposal.notes.append("tax_rate_mismatch")
    info = {
        "code": code.code if code is not None else "",
        "name": code.name if code is not None else "",
        "source": resolution.source if check != AMOUNT else "amount",
        "explanation": resolution.explanation,
        "params": resolution.params,
        "check": check,
    }
    proposal.extra["tax"] = info
    if code is not None:
        printed = next(
            (proposal.fields[n] for n in ("hst", "gst", "qst", "pst") if n in proposal.fields), None
        )
        proposal.fields["tax_code"] = Candidate(
            "tax_code",
            str(code.public_id),
            CONFIDENCE[check],
            printed.box if printed else None,
            code.name or code.code,
        )
        proposal.extra.setdefault("sources", {})["tax_code"] = "derived"
    return info

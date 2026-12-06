"""Box catalogue of the year-end slips (N-08-T03): which box codes a slip of each type may hold.

Box values are amounts (dollars, two decimals) keyed by the CRA box code as printed on the slip
(``"14"``, ``"16A"``, ``"048"``). The main boxes are named here (labels for grids, PDFs and the
Summary); "other information" codes of a slip type are accepted by pattern (T4: two digits,
T4A: three digits, T5: two digits), because the CRA adds codes from year to year. Non-amount
fields (T4 box 29 employment code, box 28 exemptions, box 50 RPP number, T5 recipient type…) are
not boxes: they live in ``Slip.details``.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext_lazy as _

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


class SlipTypeCode:
    T4 = "t4"
    T4A = "t4a"
    T5 = "t5"


#: slip type → {box code: label}, in slip order.
MAIN_BOXES: dict[str, dict[str, Any]] = {
    SlipTypeCode.T4: {
        "14": _("Employment income"),
        "16": _("Employee's CPP contributions"),
        "16A": _("Employee's second CPP contributions"),
        "17": _("Employee's QPP contributions"),
        "17A": _("Employee's second QPP contributions"),
        "18": _("Employee's EI premiums"),
        "20": _("RPP contributions"),
        "22": _("Income tax deducted"),
        "24": _("EI insurable earnings"),
        "26": _("CPP/QPP pensionable earnings"),
        "44": _("Union dues"),
        "46": _("Charitable donations"),
        "52": _("Pension adjustment"),
        "55": _("Employee's PPIP premiums"),
        "56": _("PPIP insurable earnings"),
    },
    SlipTypeCode.T4A: {
        "016": _("Pension or retirement income"),
        "018": _("Lump-sum payments"),
        "020": _("Self-employed commissions"),
        "022": _("Income tax deducted"),
        "024": _("Annuities"),
        "048": _("Fees for services"),
    },
    SlipTypeCode.T5: {
        "10": _("Actual amount of dividends other than eligible dividends"),
        "11": _("Taxable amount of dividends other than eligible dividends"),
        "12": _("Dividend tax credit for dividends other than eligible dividends"),
        "13": _("Interest from Canadian sources"),
        "14": _("Other income from Canadian sources"),
        "15": _("Foreign income"),
        "16": _("Foreign tax paid"),
        "17": _("Royalties from Canadian sources"),
        "18": _("Capital gains dividends"),
        "19": _("Accrued income: annuities"),
        "24": _("Actual amount of eligible dividends"),
        "25": _("Taxable amount of eligible dividends"),
        "26": _("Dividend tax credit for eligible dividends"),
    },
}

#: slip type → pattern of its "other information" codes.
OTHER_CODES: dict[str, re.Pattern[str]] = {
    SlipTypeCode.T4: re.compile(r"^[3-8]\d$"),
    SlipTypeCode.T4A: re.compile(r"^\d{3}$"),
    SlipTypeCode.T5: re.compile(r"^\d{2}$"),
}


def known_box(slip_type: str, code: str) -> bool:
    if code in MAIN_BOXES.get(slip_type, {}):
        return True
    pattern = OTHER_CODES.get(slip_type)
    return bool(pattern and pattern.match(code))


def label(slip_type: str, code: str) -> str:
    found = MAIN_BOXES.get(slip_type, {}).get(code)
    return (
        str(found) if found is not None else str(_("Other information %(code)s") % {"code": code})
    )


def money(value: Any) -> Decimal:
    """A box amount: Decimal rounded half-up to the cent (never float)."""
    if isinstance(value, float):
        raise TypeError("Box amounts are never floats; pass a Decimal or a string.")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{value!r} is not an amount.") from error
    if not amount.is_finite():
        raise ValueError(f"{value!r} is not an amount.")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def as_text(value: Decimal) -> str:
    return f"{money(value):.2f}"


def box_sort_key(slip_type: str, code: str) -> tuple[int, str]:
    order = list(MAIN_BOXES.get(slip_type, {}))
    return (order.index(code), code) if code in order else (len(order), code)


def add_boxes(totals: dict[str, Decimal], boxes: dict[str, Any]) -> dict[str, Decimal]:
    """``totals`` += ``boxes`` (amounts by code), in place; returns ``totals``."""
    for code, value in boxes.items():
        totals[code] = totals.get(code, ZERO) + money(value)
    return totals

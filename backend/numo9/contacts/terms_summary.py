"""A payment term in one plain-language sentence (FN-04-T03) — what documents, the terms picker
and the term editor show (wireframe FN-04.1):

    "2 % off if paid within 10 days, otherwise due in 30 days; 1.5 % per month interest after
    15 days' grace"

``summary(term, language=None)`` builds it from up to three pieces:

- the **discount** (only with a discount and a window): "2 % off if paid within 10 days";
- the **due date**, one message per due-date type (B-01 ``terms_type``): "due on receipt",
  "due in 30 days", "due at the end of the month", "due 10 days after the end of the month",
  "due on the 15th of the following month", "due on the 15th of the month" — after a discount it
  reads "…, otherwise due in 30 days";
- the **late interest** (only with a rate, FN-04-T02): "1.5 % per month interest", then
  ", compounded", " after 15 days' grace" and ", minimum 5.00" when they apply.

Pieces are gettext messages (French in the fr_CA catalogue), joined by "; " and the sentence's
first letter capitalised; numbers use the language's decimal separator (1.5 / 1,5). The
frontend has the same sentence as ICU messages (``frontend/src/finance/creditTerms``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.formats import number_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from numo9.orgsettings.models import TermsType

ZERO = Decimal("0")


def _number(value: Any, places: int | None = None) -> str:
    """``value`` in the active language: trailing zeros dropped (2.00 → 2, 1.500 → 1.5), or
    exactly ``places`` decimals (money)."""
    amount = Decimal(value or 0)
    if places is None:
        amount = amount.normalize()
        if amount == amount.to_integral():
            amount = amount.quantize(Decimal("1"))
        places = max(0, -int(amount.as_tuple().exponent))
    return str(number_format(amount, decimal_pos=places, use_l10n=True))


def _ordinal(day: int) -> str:
    """The day as an ordinal in the active language (1st / 1er, 2nd / 2, 15th / 15)."""
    language = (translation.get_language() or "en").lower()
    if language.startswith("fr"):
        return "1er" if day == 1 else str(day)
    teens = 10 <= day % 100 <= 20
    suffix = "th" if teens else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def _due(term: Any) -> str:
    days = int(term.days or 0)
    if term.terms_type == TermsType.DAYS_AFTER_MONTH_END:
        if days == 0:
            return _("due at the end of the month")
        return ngettext(
            "due %(days)d day after the end of the month",
            "due %(days)d days after the end of the month",
            days,
        ) % {"days": days}
    if term.terms_type == TermsType.DAY_OF_FOLLOWING_MONTH:
        return _("due on the %(day)s of the following month") % {"day": _ordinal(days)}
    if term.terms_type == TermsType.DAY_OF_CURRENT_MONTH:
        return _("due on the %(day)s of the month") % {"day": _ordinal(days)}
    if days == 0:
        return _("due on receipt")
    return ngettext("due in %(days)d day", "due in %(days)d days", days) % {"days": days}


def _interest(term: Any) -> str | None:
    rate = Decimal(getattr(term, "late_interest_pct", 0) or 0)
    if rate <= ZERO:
        return None
    if getattr(term, "late_interest_period", "year") == "month":
        text = _("%(rate)s %% per month interest") % {"rate": _number(rate)}
    else:
        text = _("%(rate)s %% per year interest") % {"rate": _number(rate)}
    if getattr(term, "late_interest_method", "simple") == "compound":
        text = _("%(interest)s, compounded") % {"interest": text}
    grace = int(getattr(term, "late_interest_grace_days", 0) or 0)
    if grace > 0:
        text = ngettext(
            "%(interest)s after %(days)d day's grace",
            "%(interest)s after %(days)d days' grace",
            grace,
        ) % {"interest": text, "days": grace}
    minimum = Decimal(getattr(term, "late_interest_minimum", 0) or 0)
    if minimum > ZERO:
        text = _("%(interest)s, minimum %(amount)s") % {
            "interest": text,
            "amount": _number(minimum, 2),
        }
    return text


def _sentence(term: Any) -> str:
    first = _due(term)
    pct = Decimal(getattr(term, "discount_pct", 0) or 0)
    window = int(getattr(term, "discount_days", 0) or 0)
    if pct > ZERO and window > 0:
        discount = ngettext(
            "%(pct)s %% off if paid within %(days)d day",
            "%(pct)s %% off if paid within %(days)d days",
            window,
        ) % {"pct": _number(pct), "days": window}
        first = _("%(discount)s, otherwise %(due)s") % {"discount": discount, "due": first}
    second = _interest(term)
    text = _("%(first)s; %(second)s") % {"first": first, "second": second} if second else first
    return text[:1].upper() + text[1:]


def summary(term: Any, language: str | None = None) -> str:
    """The term's sentence (module docstring), in ``language`` or the active language."""
    if language is None:
        return _sentence(term)
    with translation.override(language):
        return _sentence(term)

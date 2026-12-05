"""Bank character set and field checks (N-06-T05) — docs/payments/cpa005.md §5.

``transliterate(value, upper=False)`` — any text to what a CPA 005 alphanumeric field may hold:

1. ligatures and special letters spelled out (``Œ`` → ``OE``, ``æ`` → ``ae``, ``ß`` → ``ss``,
   ``Ø`` → ``O``, ``Ł`` → ``L``, ``Đ`` / ``Ð`` → ``D``, ``Þ`` → ``TH``; typographic quotes and
   dashes → ``'`` and ``-``);
2. accents dropped (Unicode NFKD, combining marks removed): ``Hélène Côté`` → ``Helene Cote``;
3. only ``A–Z a–z 0–9``, space and ``. , - ' & / ( ) #`` kept — anything else becomes a space;
4. spaces collapsed and trimmed; 5. upper case when the originator asks for it.

``check(settings, payments, creation_date)`` → the ``Problem``s that stop a file before it is
built (empty when every value fits): the originator's ID (10 letters or digits), data centre
(5 digits), return institution / transit / account, transaction code, names not blank once
transliterated; each payment's amount (0.01 – 99,999,999.99: ``eft.amount.range``), institution
(3 digits), transit (5), account (1–12 digits), payee name not blank (``eft.field.blank``),
cross reference at most 19 characters (it identifies returned items, so it is never cut:
``eft.field.too_long``), transaction code, due date not before the creation date
(``eft.due_date.past``). Each problem names the field, the payment (index and payee) and a
message.
"""

from __future__ import annotations

import datetime as dt
import re
import string
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field as dc_field
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext_lazy as _

from .layout import MAX_AMOUNT

#: Letters spelled out before accents are dropped (NFKD does not decompose these).
SPELLED: dict[str, str] = {
    "Œ": "OE",
    "œ": "oe",
    "Æ": "AE",
    "æ": "ae",
    "ß": "ss",
    "ẞ": "SS",
    "Ø": "O",
    "ø": "o",
    "Ł": "L",
    "ł": "l",
    "Đ": "D",
    "đ": "d",
    "Ð": "D",
    "ð": "d",
    "Þ": "TH",
    "þ": "th",
    "ı": "i",
    "‘": "'",
    "’": "'",
    "‚": "'",
    "´": "'",
    "`": "'",
    "–": "-",
    "—": "-",
    "‐": "-",
    "‑": "-",
}
ALLOWED = frozenset(string.ascii_letters + string.digits + " .,-'&/()#")
_TABLE = str.maketrans(SPELLED)


def transliterate(value: Any, *, upper: bool = False) -> str:
    """The bank character set version of ``value`` (module docstring)."""
    text = str(value if value is not None else "").translate(_TABLE)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = "".join(c if c in ALLOWED else " " for c in text)
    text = " ".join(text.split())
    return text.upper() if upper else text


@dataclass(frozen=True)
class Problem:
    """A value a CPA 005 file can't carry."""

    field: str
    code: str
    message: Any
    params: dict[str, Any] = dc_field(default_factory=dict)
    index: int | None = None  # the payment (0-based); None for the originator
    payee: str = ""

    def text(self) -> str:
        message = str(self.message)
        return message % self.params if self.params else message

    def as_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "code": self.code,
            "message": self.text(),
            "index": self.index,
            "payee": self.payee,
        }


DIGITS_MESSAGE = _("Use %(size)s digits.")


def _digits(value: Any, low: int, high: int) -> bool:
    text = str(value or "")
    return text.isdigit() and low <= len(text) <= high


def check_settings(settings: Any) -> list[Problem]:
    found: list[Problem] = []
    if not re.fullmatch(r"[A-Za-z0-9]{10}", settings.originator_id or ""):
        found.append(
            Problem(
                "originator_id",
                "eft.originator.originator_id",
                _("The originator ID is 10 letters or digits, as your bank gave it."),
            )
        )
    for name, size in (
        ("data_centre", 5),
        ("return_institution", 3),
        ("return_transit", 5),
        ("transaction_code", 3),
    ):
        if not _digits(getattr(settings, name), size, size):
            found.append(Problem(name, f"eft.originator.{name}", DIGITS_MESSAGE, {"size": size}))
    if not _digits(settings.return_account, 1, 12):
        found.append(
            Problem(
                "return_account",
                "eft.originator.return_account",
                _("The account number is 1 to 12 digits."),
            )
        )
    for name in ("short_name", "long_name"):
        if not transliterate(getattr(settings, name)):
            found.append(
                Problem(
                    name,
                    "eft.field.blank",
                    _("The %(field)s has no letters or digits the bank can read."),
                    {"field": name.replace("_", " ")},
                )
            )
    return found


def check_payment(payment: Any, index: int, creation_date: dt.date | None = None) -> list[Problem]:
    payee = transliterate(payment.payee_name)
    shown = payee or str(payment.payee_name or "")

    def problem(name: str, code: str, message: Any, **params: Any) -> Problem:
        return Problem(name, code, message, {"payee": shown, **params}, index, shown)

    found: list[Problem] = []
    try:
        amount = Decimal(payment.amount).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        amount = Decimal("0")
    if amount <= 0 or amount > MAX_AMOUNT:
        found.append(
            problem(
                "amount",
                "eft.amount.range",
                _(
                    "%(payee)s: %(amount)s can't be paid by EFT — an EFT payment is between "
                    "0.01 and 99,999,999.99."
                ),
                amount=f"{amount:,.2f}",
            )
        )
    for name, low, high in (("institution", 3, 3), ("transit", 5, 5), ("account", 1, 12)):
        if not _digits(getattr(payment, name), low, high):
            message = (
                _("%(payee)s: the %(field)s number is %(low)s to %(high)s digits.")
                if low != high
                else _("%(payee)s: the %(field)s number is %(low)s digits.")
            )
            found.append(
                problem(name, f"eft.payment.{name}", message, field=name, low=low, high=high)
            )
    if not payee:
        found.append(
            problem(
                "payee_name",
                "eft.field.blank",
                _("Payment %(n)s has no payee name the bank can read."),
                n=index + 1,
            )
        )
    if len(transliterate(payment.cross_reference)) > 19:
        found.append(
            problem(
                "cross_reference",
                "eft.field.too_long",
                _("%(payee)s: the cross reference is longer than 19 characters."),
            )
        )
    code = payment.transaction_code
    if code and not _digits(code, 3, 3):
        found.append(
            problem(
                "transaction_code",
                "eft.payment.transaction_code",
                _("%(payee)s: the transaction code is 3 digits."),
            )
        )
    if creation_date is not None and payment.due_date < creation_date:
        found.append(
            problem(
                "due_date",
                "eft.due_date.past",
                _("%(payee)s: the due date %(date)s is before the file's date."),
                date=payment.due_date.isoformat(),
            )
        )
    return found


def check(
    settings: Any, payments: Sequence[Any], creation_date: dt.date | None = None
) -> list[Problem]:
    """Every problem of the originator and the payments (module docstring)."""
    found = check_settings(settings)
    for index, payment in enumerate(payments):
        found.extend(check_payment(payment, index, creation_date))
    return found

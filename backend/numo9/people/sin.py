"""SIN validation (M-01-T05).

A Social Insurance Number is valid when:

1. it has exactly 9 digits (spaces and dashes are ignored: ``046 454 286``) and isn't all zeros;
2. its last digit is the CRA check digit (Luhn mod 10 — the same check ``python-stdnum``'s
   ``ca.sin`` applies; the existing ``orgsettings.validators.luhn_valid`` is reused, so no new
   dependency);
3. a **temporary** SIN (first digit 9, issued to non-permanent residents) has its expiry date
   (``Worker.sin_expiry``); other SINs carry none;
4. no other **active** worker of the organisation (draft, active or on leave; not terminated, not
   archived) has the same SIN. Another organisation may (a person can have two employers).
   Uniqueness can't be a database constraint on an encrypted column: candidates are narrowed by
   the clear ``sin_last3`` and only those few are decrypted and compared.

Every refusal is a ``PeopleError`` on ``sin`` / ``sin_expiry`` with a stable code
(``people.sin.format``, ``people.sin.check_digit``, ``people.sin.expiry_required``,
``people.sin.expiry_not_temporary``, ``people.sin.duplicate``). Messages never repeat the number.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from numo9.orgsettings.validators import luhn_valid

if TYPE_CHECKING:
    from .models import Worker

TEMPORARY_PREFIX = "9"


def compact(value: str | None) -> str:
    """Spaces and dashes removed (``046 454-286`` → ``046454286``); anything else is kept, so
    ``check_number`` still refuses letters."""
    return (value or "").replace(" ", "").replace("-", "").strip()


def is_temporary(sin: str) -> bool:
    return compact(sin).startswith(TEMPORARY_PREFIX)


def check_number(value: str) -> str:
    """The SIN's digits, or ``ValidationError`` (format, check digit)."""
    sin = compact(value)
    if len(sin) != 9 or not sin.isdigit() or sin == "000000000":
        raise ValidationError(_("A SIN has 9 digits, like 123 456 789."), code="people.sin.format")
    if not luhn_valid(sin):
        raise ValidationError(
            _(
                "This SIN doesn't pass the CRA check-digit test. Please re-check the number on "
                "the employee's SIN letter."
            ),
            code="people.sin.check_digit",
        )
    return sin


def errors_for(
    worker: Worker, sin: str, expiry: dt.date | None
) -> dict[str, list[ValidationError]]:
    """Every problem with ``sin`` / ``expiry`` for this worker (empty SIN: none)."""
    from .models import Worker as WorkerModel
    from .models import WorkerStatus

    problems: dict[str, list[ValidationError]] = {}
    if not sin:
        if expiry is not None:
            problems["sin_expiry"] = [
                ValidationError(
                    _("Only a temporary SIN (starting with 9) has an expiry date."),
                    code="people.sin.expiry_not_temporary",
                )
            ]
        return problems
    try:
        sin = check_number(sin)
    except ValidationError as error:
        return {"sin": [error]}
    if is_temporary(sin) and expiry is None:
        problems["sin_expiry"] = [
            ValidationError(
                _("A temporary SIN (starting with 9) needs its expiry date."),
                code="people.sin.expiry_required",
            )
        ]
    if not is_temporary(sin) and expiry is not None:
        problems["sin_expiry"] = [
            ValidationError(
                _("Only a temporary SIN (starting with 9) has an expiry date."),
                code="people.sin.expiry_not_temporary",
            )
        ]
    candidates = (
        WorkerModel._base_manager.filter(
            organisation_id=worker.organisation_id,
            sin_last3=sin[-3:],
            deleted_at__isnull=True,
        )
        .exclude(status=WorkerStatus.TERMINATED)
        .only(
            "id",
            "public_id",
            "legal_first_name",
            "legal_last_name",
            "preferred_name",
            "employee_number",
            "sin",
        )
    )
    if worker.pk:
        candidates = candidates.exclude(pk=worker.pk)
    for other in candidates:
        from .pii import plain_sin

        if plain_sin(other) == sin:
            problems.setdefault("sin", []).append(
                ValidationError(
                    _("%(name)s (%(number)s) already has this SIN in this organisation."),
                    code="people.sin.duplicate",
                    params={"name": other.display_name, "number": other.employee_number},
                )
            )
            break
    return problems

"""Step-up two-factor authentication for large tax payments (G-09-T14, A-02).

A payment of ``NUMO9_TAXPAY_STEP_UP_THRESHOLD`` (10,000.00 CAD by default) or more needs a
**fresh TOTP code** from the person's authenticator app (the A-02 allauth TOTP authenticator,
secrets encrypted with the key ring): ``require_step_up(user, amount, code)`` raises
``StepUpRequired`` — ``403 step_up_required`` — when the code is missing or wrong, or when the
person has no authenticator (they set one up first; the message says so). A code is accepted once
(allauth marks it used for the period), so a replayed request can't reuse it. Below the
threshold nothing is asked.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException


class StepUpRequired(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "step_up_required"
    default_detail = _(
        "Enter the 6-digit code from your authenticator app to send a payment of this size."
    )


def threshold() -> Decimal:
    return Decimal(str(getattr(settings, "NUMO9_TAXPAY_STEP_UP_THRESHOLD", "10000.00")))


def needs_step_up(amount: Decimal) -> bool:
    return Decimal(amount) >= threshold()


def require_step_up(user: Any, amount: Decimal, code: str | None) -> None:
    """Raise ``StepUpRequired`` unless ``code`` is a fresh TOTP code of ``user`` (module
    docstring); nothing asked below the threshold."""
    if not needs_step_up(amount):
        return
    from allauth.mfa.models import Authenticator
    from allauth.mfa.totp.internal.auth import TOTP

    authenticator = (
        Authenticator.objects.filter(user=user, type=Authenticator.Type.TOTP).first()
        if getattr(user, "is_authenticated", False)
        else None
    )
    if authenticator is None:
        raise StepUpRequired(
            _(
                "Payments of this size need two-step verification: set up an authenticator app "
                "in your account first."
            )
        )
    text = "".join((code or "").split())
    if not text or not TOTP(authenticator).validate_code(text):
        raise StepUpRequired()

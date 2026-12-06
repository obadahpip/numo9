"""How a gateway account is shown to people (P-01-T07, T13, T14): Stripe's requirement codes in
plain language and the banner of a restricted or incomplete account.

``requirement_sentences(codes)`` turns Stripe's requirement codes (``individual.dob.day``,
``external_account``, ``company.tax_id`` …) into short sentences — one per kind of information,
in Stripe's order, duplicates removed (``individual.dob.day`` / ``.month`` / ``.year`` are one
"date of birth"). A code Numo9 doesn't know yet still gets a sentence naming it (never a raw code
alone, phase plan §3.5).

``banner_for(account)`` — what the settings page and the status card show above everything else:
``None`` for an active account; otherwise ``{level, title, items, deadline, action}`` where
``level`` is ``warning`` (restricted: Stripe paused charges or payouts / requirements past due),
``info`` (onboarding: Stripe still needs details or is verifying) or ``error`` (rejected).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from typing import Any

from django.utils.functional import Promise
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import GatewayStatus, PaymentGatewayAccount

#: Requirement code prefixes → sentence (first match wins; ``*`` = any person-like prefix).
_PERSON = ("individual", "representative", "person")
RULES: tuple[tuple[str, Promise], ...] = (
    ("external_account", gettext_lazy("A bank account for payouts")),
    ("*.dob", gettext_lazy("Business representative's date of birth")),
    ("*.first_name", gettext_lazy("Business representative's legal name")),
    ("*.last_name", gettext_lazy("Business representative's legal name")),
    ("*.address", gettext_lazy("Business representative's home address")),
    ("*.id_number", gettext_lazy("Business representative's social insurance number (SIN)")),
    ("*.verification", gettext_lazy("A photo ID of the business representative")),
    ("*.email", gettext_lazy("Business representative's email address")),
    ("*.phone", gettext_lazy("Business representative's phone number")),
    ("*.relationship", gettext_lazy("Business representative's job title and role")),
    (
        "business_profile.url",
        gettext_lazy("Your business website, or a description of what you sell"),
    ),
    ("business_profile.product_description", gettext_lazy("A description of what you sell")),
    ("business_profile.mcc", gettext_lazy("Your industry")),
    ("business_profile", gettext_lazy("Your business profile")),
    ("business_type", gettext_lazy("Your type of business (corporation, sole proprietorship…)")),
    ("company.name", gettext_lazy("Your business's legal name")),
    ("company.tax_id", gettext_lazy("Your business number (BN)")),
    ("company.address", gettext_lazy("Your business address")),
    ("company.phone", gettext_lazy("Your business phone number")),
    ("company.verification", gettext_lazy("A document showing your business is registered")),
    ("company.directors_provided", gettext_lazy("The directors of the business")),
    ("company.owners_provided", gettext_lazy("The owners of the business")),
    ("company.executives_provided", gettext_lazy("The executives of the business")),
    ("directors", gettext_lazy("The directors of the business")),
    ("owners", gettext_lazy("The owners of the business")),
    ("executives", gettext_lazy("The executives of the business")),
    ("company", gettext_lazy("Details of your business")),
    ("tos_acceptance", gettext_lazy("Accept Stripe's services agreement")),
    (
        "settings.payments.statement_descriptor",
        gettext_lazy("The name customers see on their card statements"),
    ),
)


def _matches(code: str, prefix: str) -> bool:
    candidates = [f"{p}{prefix[1:]}" for p in _PERSON] if prefix.startswith("*") else [prefix]
    for candidate in candidates:
        if (
            code == candidate
            or code.startswith(candidate + ".")
            or code.startswith(candidate + "_")
        ):
            return True
        # person tokens: person_1AbC.dob.day
        if prefix.startswith("*") and "." in code:
            head, _sep, rest = code.partition(".")
            if head.startswith("person_") and f".{rest}".startswith(prefix[1:]):
                return True
    return False


def requirement_sentence(code: str) -> str:
    for prefix, sentence in RULES:
        if _matches(code, prefix):
            return str(sentence)
    return _("Other information Stripe asked for (%(code)s)") % {"code": code}


def requirement_sentences(codes: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for code in codes:
        sentence = requirement_sentence(str(code))
        if sentence not in seen:
            seen.append(sentence)
    return seen


def deadline_of(account: PaymentGatewayAccount) -> dt.datetime | None:
    value = (account.requirements or {}).get("current_deadline")
    if not value:
        return None
    try:
        return dt.datetime.fromtimestamp(int(value), tz=dt.UTC)
    except (TypeError, ValueError, OverflowError):
        return None


def banner_for(account: PaymentGatewayAccount | None) -> dict[str, Any] | None:
    """The banner of an account that isn't active (module docstring)."""
    if account is None or account.status in (GatewayStatus.ACTIVE, GatewayStatus.DISCONNECTED):
        return None
    deadline = deadline_of(account)
    items = requirement_sentences(account.past_due or account.currently_due)
    if account.status == GatewayStatus.REJECTED:
        return {
            "level": "error",
            "title": _(
                "Stripe declined this account, so it can't accept payments. Contact Stripe "
                "support, or disconnect and record payments manually."
            ),
            "items": [],
            "deadline": None,
            "action": "support",
        }
    if account.status == GatewayStatus.RESTRICTED:
        if not account.charges_enabled and not account.payouts_enabled:
            title = _("Stripe has paused payments and payouts until it gets more information.")
        elif not account.charges_enabled:
            title = _("Stripe has paused payments until it gets more information.")
        elif not account.payouts_enabled:
            title = _("Stripe has paused payouts until it gets more information.")
        else:
            title = _("Stripe needs more information, or it will pause payments and payouts.")
        return {
            "level": "warning",
            "title": title,
            "items": items,
            "deadline": deadline.isoformat() if deadline else None,
            "action": "finish_setup",
        }
    pending = (account.requirements or {}).get("pending_verification") or []
    if not items and (pending or account.details_submitted):
        return {
            "level": "info",
            "title": _("Stripe is checking your details. This usually takes a few minutes."),
            "items": [],
            "deadline": None,
            "action": "refresh",
        }
    return {
        "level": "info",
        "title": (
            _("Stripe needs one more detail before you can accept payments.")
            if len(items) == 1
            else _("Stripe needs a few more details before you can accept payments.")
        ),
        "items": items,
        "deadline": deadline.isoformat() if deadline else None,
        "action": "finish_setup",
    }

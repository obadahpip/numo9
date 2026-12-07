"""Acquisition attribution (U-08-T07): captured for every new organisation at creation.

``record_attribution(organisation=…, source=…, data=…)`` stores one
``AcquisitionAttribution`` row in the creating transaction. ``data`` holds what the sign-up form
received — ``referral_source`` (or ``referral_code``, the lead forms' name), ``utm_source`` …
``utm_content``, ``promo_code``, ``referrer``, ``landing_path`` — each trimmed to its column;
unknown keys are ignored. Query strings and fragments are dropped from ``referrer`` and
``landing_path`` (they can carry addresses or tokens). The website sends the visitor's **first
touch** (Q-02-T06): the source of the first page of the visit, not of the sign-up page.
Organisations are recorded by every creation path: self sign-up, the in-app "new
organisation" (by an owner or a practice), and demo conversion; an accountant's sign-up is
recorded on the practice.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from numo9.tenancy.models import Organisation, Practice

from .models import AcquisitionAttribution

#: Field → column length (``AcquisitionAttribution``).
FIELDS: dict[str, int] = {
    "referral_source": 100,
    "utm_source": 100,
    "utm_medium": 100,
    "utm_campaign": 100,
    "utm_term": 100,
    "utm_content": 100,
    "promo_code": 64,
    "referrer": 500,
    # First page of the website visit (Q-02-T06: first touch kept in the tab's sessionStorage).
    "landing_path": 300,
    # The package and billing interval chosen on the website's pricing page (Q-01-T16).
    "chosen_package": 32,
    "chosen_interval": 8,
}


def clean(data: Mapping[str, Any] | None) -> dict[str, str]:
    values: dict[str, str] = {}
    source = dict(data or {})
    # The sign-up form names them package / interval.
    source.setdefault("chosen_package", source.get("package"))
    source.setdefault("chosen_interval", source.get("interval"))
    source["referral_source"] = source.get("referral_source") or source.get("referral_code")
    for name, limit in FIELDS.items():
        raw = source.get(name)
        if raw in (None, ""):
            continue
        text = " ".join(str(raw).split())
        if name in ("referrer", "landing_path"):
            text = text.split("?", 1)[0].split("#", 1)[0]
        text = text[:limit]
        values[name] = text.upper() if name == "promo_code" else text
    return values


def record_attribution(
    *,
    source: str,
    organisation: Organisation | None = None,
    practice: Practice | None = None,
    data: Mapping[str, Any] | None = None,
) -> AcquisitionAttribution:
    subject: dict[str, Any] = (
        {"organisation": organisation} if organisation is not None else {"practice": practice}
    )
    row, _created = AcquisitionAttribution.objects.update_or_create(
        **subject, defaults={"source": source, **clean(data)}
    )
    return row

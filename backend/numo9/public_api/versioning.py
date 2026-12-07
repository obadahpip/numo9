"""Version headers of the public API (W-01-T34, ADR-0019 § Versioning and deprecation).

Every response under ``/api/public/v1/`` — success, problem or 404 — carries
``Numo9-Api-Version: 1``. When a later major version deprecates v1, the deployment sets::

    NUMO9_PUBLIC_API_DEPRECATION = {
        "1": {"deprecated_at": "2027-06-01T00:00:00Z", "sunset": "2028-06-01T00:00:00Z"}
    }

and from ``deprecated_at`` every v1 response also carries ``Deprecation: @<unix seconds>``
(RFC 9745), ``Sunset: <HTTP date>`` (RFC 8594) and ``Link: <…/developers/changelog>;
rel="deprecation"``. From the sunset date v1 answers **410 Gone** (problem
``api_version_sunset``) — except the API root and the OpenAPI document, so integrators can still
read what changed. A sunset less than 12 months after the deprecation is refused by
``schedule()`` (``ImproperlyConfigured``): the policy promises 12 months.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from email.utils import format_datetime
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone
from django.utils.dateparse import parse_datetime

API_VERSION = "1"
VERSION_HEADER = "Numo9-Api-Version"
CHANGELOG = "/developers/changelog"
MIN_NOTICE = dt.timedelta(days=365)


@dataclass(frozen=True)
class Schedule:
    deprecated_at: dt.datetime
    sunset: dt.datetime


def _moment(value: Any, name: str) -> dt.datetime:
    moment = value if isinstance(value, dt.datetime) else parse_datetime(str(value))
    if moment is None:
        raise ImproperlyConfigured(f"NUMO9_PUBLIC_API_DEPRECATION: {name} is not a date-time")
    return moment if timezone.is_aware(moment) else timezone.make_aware(moment, dt.UTC)


def schedule(version: str = API_VERSION) -> Schedule | None:
    raw = (getattr(settings, "NUMO9_PUBLIC_API_DEPRECATION", None) or {}).get(version)
    if not raw:
        return None
    found = Schedule(
        _moment(raw["deprecated_at"], "deprecated_at"), _moment(raw["sunset"], "sunset")
    )
    if found.sunset - found.deprecated_at < MIN_NOTICE:
        raise ImproperlyConfigured(
            "NUMO9_PUBLIC_API_DEPRECATION: the sunset must be at least 12 months after the "
            "deprecation (ADR-0019)."
        )
    return found


def headers(now: dt.datetime | None = None, base_url: str = "") -> dict[str, str]:
    now = now or timezone.now()
    out = {VERSION_HEADER: API_VERSION}
    plan = schedule()
    if plan is not None and now >= plan.deprecated_at:
        out["Deprecation"] = f"@{int(plan.deprecated_at.timestamp())}"
        out["Sunset"] = format_datetime(plan.sunset.astimezone(dt.UTC), usegmt=True)
        out["Link"] = f'<{base_url}{CHANGELOG}>; rel="deprecation"'
    return out


def sunset_passed(now: dt.datetime | None = None) -> Schedule | None:
    plan = schedule()
    if plan is not None and (now or timezone.now()) >= plan.sunset:
        return plan
    return None

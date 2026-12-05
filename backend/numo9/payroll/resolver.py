"""Which edition a pay date uses (N-12-T09): ``edition_for(jurisdiction, pay_date)``.

The edition in force on the **pay date** — active or superseded with ``effective_from ≤ pay date
< effective_until`` (N-12-T08 keeps exactly one). Every edition covers federal and all 13
provinces and territories (ADR-0014), so the jurisdiction only has to be a known one; it stays in
the signature so a later per-jurisdiction edition (e.g. a Revenu Québec-only update) changes no
caller. No edition in force → ``PayrollError`` ``payroll.edition.none``.

Cached in Django's cache (Redis in staging/production) under a versioned key
``payroll:edition:{version}:{pay date}`` → the edition id; the version goes up whenever an edition
is saved or deleted (activation, supersession), at once and again on commit, so a new edition is
visible on the next call — the ADR-0004 pattern of the entitlement cache.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.utils.translation import gettext as _

from .jurisdictions import ALL_JURISDICTIONS
from .models import PayrollEdition, PayrollError

PREFIX = "payroll:edition"
VERSION_KEY = f"{PREFIX}:ver"
TTL = 60 * 60 * 24  # seconds; superseded versions are never read again
NONE = 0  # cached "no edition in force"


def _version() -> int:
    cache.add(VERSION_KEY, 1, timeout=None)
    value = cache.get(VERSION_KEY)
    return int(value) if value is not None else 1


def _bump_now() -> None:
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, _version() + 1, timeout=None)


def bump_version() -> None:
    """Invalidate every cached pay-date → edition answer (now and when the transaction commits)."""
    _bump_now()
    transaction.on_commit(_bump_now)


def on_edition_change(sender: Any, **kwargs: Any) -> None:
    bump_version()


def _lookup(pay_date: dt.date) -> int:
    for edition in PayrollEdition.objects.in_force().filter(effective_from__lte=pay_date):
        if edition.in_force_on(pay_date):
            return int(edition.pk)
    return NONE


def edition_id_for(jurisdiction: str, pay_date: dt.date) -> int | None:
    if jurisdiction not in ALL_JURISDICTIONS:
        raise PayrollError.on(
            "jurisdiction",
            _("%(code)s isn't a Canadian payroll jurisdiction.") % {"code": jurisdiction},
            "payroll.edition.jurisdiction",
        )
    key = f"{PREFIX}:{_version()}:{pay_date.isoformat()}"
    found = cache.get(key)
    if found is None:
        found = _lookup(pay_date)
        cache.set(key, found, timeout=TTL)
    return int(found) or None


def edition_for(jurisdiction: str, pay_date: dt.date) -> PayrollEdition:
    edition_id = edition_id_for(jurisdiction, pay_date)
    edition = (
        PayrollEdition.objects.filter(pk=edition_id).first() if edition_id is not None else None
    )
    if edition is None or not edition.in_force_on(pay_date):
        if edition is not None:  # stale entry (should not happen): look again without the cache
            bump_version()
            return edition_for(jurisdiction, pay_date)
        raise PayrollError.on(
            "pay_date",
            _(
                "No payroll tables are in force on %(date)s. The Platform Owner must load and "
                "activate the CRA edition for that date first."
            )
            % {"date": pay_date.isoformat()},
            "payroll.edition.none",
        )
    return edition

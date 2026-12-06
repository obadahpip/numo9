"""Audit viewer labels and scope of year-end slips (N-08-T25, A-04).

Business events, written where they happen (``event``): ``yearend.slip_year.reviewed`` /
``.reopened`` / ``.generated`` (``workflow``), ``yearend.filing.generated`` and
``yearend.filing.validated`` (``filings`` / ``validation``), ``yearend.slip.amended`` and
``yearend.slip.cancelled`` (``amendments`` — a change after generation, with the reason),
``yearend.slip_year.issued`` (``issue`` — slips issued to employees, N-08-T18). Every
year-end model also gets the generic created / updated / deleted diffs (``AuditedModel``).
``ACTIONS`` and ``SCOPE_TYPES`` are registered in ``YearendConfig.ready``: labelled events and
``?scope=yearend`` in the audit viewer.
"""

from __future__ import annotations

from typing import Any

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

ACTIONS: dict[str, Promise] = {
    "yearend.slip_year.reviewed": _("Year-end slips reviewed"),
    "yearend.slip_year.reopened": _("Year-end slips reopened"),
    "yearend.slip_year.generated": _("Year-end XML returns generated"),
    "yearend.filing.generated": _("Year-end XML return written"),
    "yearend.filing.validated": _("Year-end XML return validated"),
    "yearend.slip.amended": _("Slip amended after filing"),
    "yearend.slip.cancelled": _("Slip cancelled after filing"),
    "yearend.slip_year.issued": _("Year-end slips issued to employees"),
}

SCOPE_TYPES: tuple[str, ...] = (
    "yearend.SlipYear",
    "yearend.Slip",
    "yearend.SlipSummary",
    "yearend.SlipFiling",
    "yearend.TransmitterSettings",
    "yearend.T4ABoxMapping",
    "yearend.T5AccountFlag",
    "yearend.T5Recipient",
    "yearend.T5Payment",
    "yearend.SlipIssue",
)


def event(action: str, obj: Any, *, meta: dict[str, Any] | None = None, user: Any = None) -> None:
    """Record one year-end business event (no personal identifiers in ``meta``)."""
    from numo9.audit.service import record

    record(
        action,
        obj=obj,
        meta=meta or {},
        actor=user if getattr(user, "is_authenticated", False) else None,
    )

"""Slip year workflow (N-08-T20): review, reopen and generate.

- ``review(slip_year)`` — open → reviewed (the slips were checked; changes need a reopen);
- ``reopen(slip_year)`` — reviewed → open;
- ``generate(slip_year)`` — reviewed → generated: one original XML return per slip type that has
  slips (``filings.generate_filing``), all or nothing (a blocking problem on any return refuses the
  whole generation), each validated when the CRA schema of the year is installed.
"""

from __future__ import annotations

import contextlib
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from . import xsd
from .audit import event
from .filings import generate_filing
from .models import ReportType, Slip, SlipFiling, SlipType, SlipYear, SlipYearStatus, YearendError
from .validation import validate_filing


def _user(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def review(slip_year: SlipYear, user: Any = None) -> SlipYear:
    with org_context(slip_year.organisation):
        slip_year.transition(SlipYearStatus.REVIEWED, _user(user))
        event(
            "yearend.slip_year.reviewed",
            slip_year,
            meta={"tax_year": slip_year.tax_year},
            user=user,
        )
        return slip_year


def reopen(slip_year: SlipYear, user: Any = None) -> SlipYear:
    with org_context(slip_year.organisation):
        slip_year.transition(SlipYearStatus.OPEN, _user(user))
        event(
            "yearend.slip_year.reopened",
            slip_year,
            meta={"tax_year": slip_year.tax_year},
            user=user,
        )
        return slip_year


@transaction.atomic
def generate(slip_year: SlipYear, user: Any = None) -> list[SlipFiling]:
    if slip_year.status != SlipYearStatus.REVIEWED:
        raise YearendError.on(
            "status",
            _("Review the slips before generating the XML."),
            "yearend.slip_year.not_reviewed",
        )
    with org_context(slip_year.organisation):
        types = [
            t
            for t in SlipType.values
            if Slip.objects.filter(
                slip_year=slip_year, slip_type=t, is_current=True, deleted_at__isnull=True
            )
            .exclude(report_type=ReportType.CANCELLED)
            .exists()
        ]
        if not types:
            raise YearendError.on(
                "slips", _("There are no slips to file for this year."), "yearend.slip_year.empty"
            )
        filings = [generate_filing(slip_year, t, user=user) for t in types]
        slip_year.transition(SlipYearStatus.GENERATED, _user(user))
        event(
            "yearend.slip_year.generated",
            slip_year,
            meta={"tax_year": slip_year.tax_year, "references": [f.reference for f in filings]},
            user=user,
        )
    for filing in filings:
        with contextlib.suppress(xsd.SchemaBundleMissing):
            validate_filing(filing)
    return filings

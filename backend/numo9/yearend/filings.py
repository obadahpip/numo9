"""Stored XML filings (N-08-T14): ``generate_filing`` writes a return with the XML writer and keeps
it as a ``SlipFiling`` — the history the hub lists and downloads.

- the T619 submission reference (``sbmt_ref_id``) is ``N9`` + a six-digit number, the next one of
  the organisation (allocated under a lock on the slip year; unique per organisation);
- a return with **blocking** problems is refused (``yearend.filing.blocked``, the problems listed);
  warnings are stored with the filing;
- the Summary written is saved first (``summaries.save_summary``: the original until the year is
  generated, an amended Summary after), so the filing points at the Summary it carries;
- the slips carried are recorded in document order (``{"id", "holder", "report_type"}``): an
  amended return later carries only the amended / cancelled slips no filing carries yet.
"""

from __future__ import annotations

import hashlib
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .audit import event
from .models import ReportType, SlipFiling, SlipType, SlipYear, YearendError
from .summaries import save_summary
from .xmlwriter import ReturnXml, build_return, layout_version

PREFIX = "N9"


def next_reference(organisation: Any) -> str:
    """``N9000001``, ``N9000002``… — the organisation's next submission reference."""
    last = (
        SlipFiling._base_manager.filter(organisation=organisation, reference__startswith=PREFIX)
        .aggregate(m=Max("reference"))
        .get("m")
    )
    number = int(last[len(PREFIX) :]) + 1 if last and last[len(PREFIX) :].isdigit() else 1
    return f"{PREFIX}{number:06d}"


def _user(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


@transaction.atomic
def generate_filing(
    slip_year: SlipYear,
    slip_type: str,
    report_type: str = ReportType.ORIGINAL,
    *,
    user: Any = None,
    note: str = "",
) -> SlipFiling:
    """Write and store the return (module docstring)."""
    if slip_type not in SlipType.values:
        raise YearendError.on("slip_type", _("Choose T4, T4A or T5."), "yearend.slip.type")
    organisation = slip_year.organisation
    with org_context(organisation):
        SlipYear.objects.select_for_update().filter(pk=slip_year.pk).first()
        reference = next_reference(organisation)
        built: ReturnXml = build_return(
            slip_year, slip_type, report_type, reference=reference, note=note
        )
        if built.blocking:
            raise YearendError(
                {
                    "filing": [
                        ValidationError(p.message, code="yearend.filing.blocked")
                        for p in built.blocking
                    ]
                }
            )
        summary = save_summary(slip_year, slip_type)
        filing = SlipFiling(
            organisation=organisation,
            slip_year=slip_year,
            slip_type=slip_type,
            report_type=report_type,
            reference=reference,
            xml=built.xml.decode("utf-8"),
            sha256=hashlib.sha256(built.xml).hexdigest(),
            slip_count=len(built.slips),
            slips=[
                {
                    "id": str(s.public_id),
                    "holder": s.holder_key,
                    "report_type": s.report_type_code,
                }
                for s in built.slips
            ],
            summary=summary,
            problems=[p.as_dict() for p in built.problems],
            layout_version=layout_version(),
            created_by=_user(user),
        )
        filing.save()
        event(
            "yearend.filing.generated",
            filing,
            meta={
                "tax_year": slip_year.tax_year,
                "slip_type": slip_type,
                "report_type": report_type,
                "reference": reference,
                "slips": filing.slip_count,
                "sha256": filing.sha256,
            },
            user=user,
        )
        return filing

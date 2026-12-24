"""The year-end hub's read model (N-08-T20): what ``GET /payroll/year-end/<year>`` and the slip
grids answer.

- ``overview(organisation, tax_year)`` — the slip year (or what it will be: status open, due date),
  readiness cards, per slip type the slips, Summary totals and latest filing, whether the CRA
  schema bundle of the year is installed, the builders available;
- ``readiness(...)`` — the cards, each ``{key, status, count, message, fix}`` with status
  **ready** / **attention** (can go on, should be fixed) / **blocked** (stops generating the XML) /
  **info**; ``fix`` is the hub-relative screen that fixes it (payroll settings, T5 worksheet, the
  grid);
- ``slip_json(slip)`` / ``filing_json(filing)`` — the grid rows and the filing list (identifiers
  masked: a SIN or BN is never answered in full here).

``BUILDERS`` — slip type → callable(slip_year, user) that (re)builds that type's original slips of
an open year: T4 (N-08-T05, from the posted payroll), T4A (N-08-T09) and T5 (N-08-T12).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from . import xsd
from .models import (
    ReportType,
    Slip,
    SlipFiling,
    SlipType,
    SlipYear,
    SlipYearStatus,
    due_date,
)
from .reminders import efile_required
from .summaries import compute_summary
from .t4 import build_t4_slips
from .t4a import build_t4a_slips
from .t5_slips import build_t5_slips
from .transmitter import transmitter_for
from .xmlwriter import filer, holder_name

#: Seam: slip type → callable(slip_year, user) building that type's slips.
BUILDERS: dict[str, Callable[[SlipYear, Any], Any]] = {
    SlipType.T4: build_t4_slips,
    SlipType.T4A: build_t4a_slips,
    SlipType.T5: build_t5_slips,
}

READY, ATTENTION, BLOCKED, INFO = "ready", "attention", "blocked", "info"


def slip_year_for(organisation: Any, tax_year: int, *, create: bool = False) -> SlipYear | None:
    with org_context(organisation):
        found: SlipYear | None = SlipYear.objects.filter(
            tax_year=tax_year, deleted_at__isnull=True
        ).first()
        if found is None and create:
            found = SlipYear(organisation=organisation, tax_year=tax_year)
            found.clean()
            found.save()
        return found


def masked_identifier(slip: Slip) -> str:
    worker: Any = slip.worker
    recipient: Any = slip.recipient
    contact: Any = slip.contact
    if worker is not None:
        return f"*** *** {worker.sin_last3}" if worker.sin_last3 else ""
    if recipient is not None:
        return str(recipient.identifier_masked)
    digits = "".join(ch for ch in (getattr(contact, "tax_id", "") or "")[:9] if ch.isdigit())
    return f"****** {digits[-3:]}" if len(digits) == 9 else ""


def slip_problems(slip: Slip) -> list[dict[str, str]]:
    """What the slip still needs (shown as chips in the grid)."""
    found: list[dict[str, str]] = []
    worker: Any = slip.worker
    recipient: Any = slip.recipient
    if worker is not None and not worker.sin_last3:
        found.append({"code": "no_sin", "message": _("No SIN: the slip is filed with zeros.")})
    if recipient is not None and not recipient.has_identifier:
        found.append({"code": "no_identifier", "message": _("No SIN or business number.")})
    if (
        slip.slip_type == SlipType.T4
        and slip.report_type != ReportType.CANCELLED
        and not (slip.details or {}).get("dental_benefit_code")
    ):
        found.append(
            {"code": "no_dental_code", "message": _("Box 45 dental benefits code missing.")}
        )
    if slip.slip_type == SlipType.T4:
        # caps and consistency against the year's edition (N-08-T06)
        from .t4_checks import check_slip

        found.extend(
            {"code": v.code, "message": v.message, "severity": v.severity, "box": v.box}
            for v in check_slip(slip)
            if v.code != "yearend.t4.no_edition"
        )
    return found


def slip_json(slip: Slip) -> dict[str, Any]:
    return {
        "id": str(slip.public_id),
        "slip_type": slip.slip_type,
        "report_type": slip.report_type,
        "report_type_code": slip.report_type_code,
        "is_current": slip.is_current,
        "holder": {
            "kind": slip.holder_key.split(":", 1)[0],
            "name": holder_name(slip),
            "identifier": masked_identifier(slip),
        },
        "province": slip.province,
        "boxes": dict(slip.boxes),
        "box_labels": {code: box_catalogue.label(slip.slip_type, code) for code in slip.boxes},
        "details": dict(slip.details or {}),
        "reason": slip.reason,
        "replaces": str(slip.replaces.public_id) if slip.replaces_id and slip.replaces else None,
        "created_at": slip.created_at.isoformat() if slip.created_at else None,
        "problems": slip_problems(slip),
    }


def filing_json(filing: SlipFiling) -> dict[str, Any]:
    return {
        "id": str(filing.public_id),
        "slip_type": filing.slip_type,
        "report_type": filing.report_type,
        "reference": filing.reference,
        "file_name": filing.file_name,
        "slip_count": filing.slip_count,
        "sha256": filing.sha256,
        "created_at": filing.created_at.isoformat() if filing.created_at else None,
        "valid": filing.valid,
        "validated_at": filing.validated_at.isoformat() if filing.validated_at else None,
        "schema_version": filing.schema_version,
        "issues": list(filing.validation or []),
        "warnings": list(filing.problems or []),
    }


def current_slips(slip_year: SlipYear, slip_type: str | None = None) -> list[Slip]:
    rows = Slip.objects.filter(
        slip_year=slip_year, is_current=True, deleted_at__isnull=True
    ).select_related("worker", "contact", "recipient", "replaces")
    if slip_type:
        rows = rows.filter(slip_type=slip_type)
    return sorted(rows, key=lambda s: (s.slip_type, holder_name(s).lower(), s.province))


def bundle_installed(tax_year: int) -> bool:
    try:
        return xsd.read_manifest(tax_year).installed
    except xsd.SchemaBundleMissing:
        return False


def _card(key: str, status: str, message: str, *, count: int = 0, fix: str = "") -> dict[str, Any]:
    return {"key": key, "status": status, "count": count, "message": message, "fix": fix}


def _pier_cards(organisation: Any, tax_year: int) -> list[dict[str, Any]]:
    """The PIER-style review card (N-08-T07): CPP / CPP2 / EI deducted short on the T4 pay."""
    from .pier import review

    report = review(organisation, tax_year)
    if not report.rows:
        return []
    short = report.shortfalls
    if not short:
        return [
            _card(
                "pier",
                READY,
                _("CPP, CPP2 and EI deducted as expected for %(count)s employees.")
                % {"count": len(report.rows)},
                count=len(report.rows),
                fix="payroll/year-end?tab=t4",
            )
        ]
    owed = box_catalogue.money(report.total_shortfall + report.total_employer_shortfall)
    return [
        _card(
            "pier",
            ATTENTION,
            _(
                "%(count)s employees had CPP or EI deducted short: %(amount)s is owed with the "
                "employer's share. Review the shortfall report."
            )
            % {"count": len(short), "amount": f"{owed:,.2f}"},
            count=len(short),
            fix="payroll/year-end?tab=t4",
        )
    ]


def _field_labels(instance: Any, names: list[str]) -> list[str]:
    """Field names as people read them: ``transmitter_number`` → "Transmitter number"."""
    labels = []
    for name in names:
        label = str(instance._meta.get_field(name).verbose_name)
        labels.append(label[:1].upper() + label[1:])
    return labels


def latest_payroll_year(organisation: Any) -> int | None:
    """The tax year of the organisation's latest pay run (its pay date): the year the year-end
    page opens on — never a year with nothing to file while another has pay."""
    from numo9.payroll.run_models import PayRun

    with org_context(organisation):
        latest = (
            PayRun.objects.filter(deleted_at__isnull=True)
            .order_by("-pay_date")
            .values_list("pay_date", flat=True)
            .first()
        )
    return latest.year if latest is not None else None


def readiness(organisation: Any, tax_year: int, slip_year: SlipYear | None) -> list[dict[str, Any]]:
    from .t5 import worksheet

    cards: list[dict[str, Any]] = []
    with org_context(organisation):
        transmitter = transmitter_for(organisation)
        cards.append(
            _card(
                "transmitter",
                READY,
                _("Transmitter details are complete."),
                fix="payroll/settings",
            )
            if transmitter.complete
            else _card(
                "transmitter",
                BLOCKED,
                _("Transmitter details are missing: %(fields)s.")
                % {"fields": ", ".join(_field_labels(transmitter, transmitter.missing()))},
                count=len(transmitter.missing()),
                fix="payroll/settings",
            )
        )
        slips = current_slips(slip_year) if slip_year is not None else []
        by_type = {t: [s for s in slips if s.slip_type == t] for t in SlipType.values}
        probe = slip_year or SlipYear(organisation=organisation, tax_year=tax_year)
        needs_rp = bool(by_type[SlipType.T4] or by_type[SlipType.T4A])
        if needs_rp and not filer(probe, SlipType.T4).account:
            cards.append(
                _card(
                    "accounts",
                    BLOCKED,
                    _("Add the payroll program account (RP) on Tax registrations."),
                    fix="settings/tax-registrations",
                )
            )
        if by_type[SlipType.T5] and not probe.rz_account:
            cards.append(
                _card(
                    "accounts",
                    BLOCKED,
                    _("Enter the T5 filer account (RZ) of the year."),
                    fix="payroll/year-end",
                )
            )
        for slip_type in SlipType.values:
            rows = by_type[slip_type]
            label = SlipType(slip_type).label
            problems = sum(1 for s in rows if slip_problems(s))
            if not rows:
                waiting = slip_type not in BUILDERS
                cards.append(
                    _card(
                        slip_type,
                        INFO,
                        _("%(type)s slips are prepared from the posted payroll.") % {"type": label}
                        if waiting
                        else _("No %(type)s slips yet: build them from the year's records.")
                        % {"type": label},
                    )
                )
            elif problems:
                cards.append(
                    _card(
                        slip_type,
                        ATTENTION,
                        _("%(count)s %(type)s slips need attention.")
                        % {"count": problems, "type": label},
                        count=problems,
                        fix=f"payroll/year-end?tab={slip_type}",
                    )
                )
            else:
                cards.append(
                    _card(
                        slip_type,
                        READY,
                        _("%(count)s %(type)s slips ready.") % {"count": len(rows), "type": label},
                        count=len(rows),
                        fix=f"payroll/year-end?tab={slip_type}",
                    )
                )
        cards.extend(_pier_cards(organisation, tax_year))
        sheet = worksheet(organisation, tax_year)
        t5_problems = len(sheet.get("problems", []))
        if t5_problems:
            cards.append(
                _card(
                    "t5_worksheet",
                    ATTENTION,
                    _("The T5 worksheet has %(count)s problems to fix.") % {"count": t5_problems},
                    count=t5_problems,
                    fix="payroll/year-end/t5",
                )
            )
        cards.append(
            _card(
                "schema",
                READY,
                _("The CRA schema of %(year)s is installed: the XML is validated.")
                % {"year": tax_year},
            )
            if bundle_installed(tax_year)
            else _card(
                "schema",
                ATTENTION,
                _(
                    "The CRA schema of %(year)s is not installed yet: the XML can be generated "
                    "but not validated."
                )
                % {"year": tax_year},
            )
        )
    return cards


def overview(organisation: Any, tax_year: int) -> dict[str, Any]:
    from .issue import issue_summary

    slip_year = slip_year_for(organisation, tax_year)
    with org_context(organisation):
        types: dict[str, Any] = {}
        for slip_type in SlipType.values:
            rows = current_slips(slip_year, slip_type) if slip_year is not None else []
            filings = (
                SlipFiling.objects.filter(
                    slip_year=slip_year, slip_type=slip_type, deleted_at__isnull=True
                ).order_by("-created_at")
                if slip_year is not None
                else SlipFiling.objects.none()
            )
            latest = filings.first()
            summary = compute_summary(slip_year, slip_type) if slip_year is not None else None
            types[slip_type] = {
                "label": SlipType(slip_type).label,
                "slip_count": sum(1 for s in rows if s.report_type != ReportType.CANCELLED),
                "amended": sum(1 for s in rows if s.report_type == ReportType.AMENDED),
                "cancelled": sum(1 for s in rows if s.report_type == ReportType.CANCELLED),
                "totals": (
                    {k: box_catalogue.as_text(v) for k, v in summary.totals.items()}
                    if summary
                    else {}
                ),
                "latest_filing": filing_json(latest) if latest is not None else None,
                "unfiled_changes": sum(
                    1
                    for s in rows
                    if s.report_type != ReportType.ORIGINAL
                    and latest is not None
                    and not any(
                        str(item.get("id")) == str(s.public_id) for f in filings for item in f.slips
                    )
                ),
                "can_build": slip_type in BUILDERS,
                # > 5 slips of the type: the CRA requires Internet filing (N-08-T22)
                "efile_required": efile_required(
                    sum(1 for s in rows if s.report_type != ReportType.CANCELLED)
                ),
            }
        status = slip_year.status if slip_year is not None else SlipYearStatus.OPEN
        return {
            "tax_year": tax_year,
            "exists": slip_year is not None,
            "status": status,
            "due_date": due_date(tax_year).isoformat(),
            "rz_account": slip_year.rz_account if slip_year is not None else "",
            "reviewed_at": (
                slip_year.reviewed_at.isoformat() if slip_year and slip_year.reviewed_at else None
            ),
            "generated_at": (
                slip_year.generated_at.isoformat() if slip_year and slip_year.generated_at else None
            ),
            "schema_installed": bundle_installed(tax_year),
            "readiness": readiness(organisation, tax_year, slip_year),
            "types": types,
            "issue": issue_summary(slip_year),  # N-08-T18
            "latest_payroll_year": latest_payroll_year(organisation),
        }

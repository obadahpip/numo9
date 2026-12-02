"""The "Ready to file" checklist of a return (G-04-T06; one service for the GST/HST and the QST
return): what still stands between the period's books and filing.

``checklist(period, tax_return=None)`` → ``{"ready", "items"}``. Each item is ``{"code",
"severity", "ok", "count", "label", "url"}``; ``ready`` when no **blocker** fails. The items, in
order:

- ``bank_uncoded`` (blocker) — bank statement lines dated in the period not coded or matched
  (F-04/F-05: uncoded lines may hide tax);
- ``draft_invoices`` / ``draft_bills`` (blocker) — invoices and bills dated in the period
  still draft or awaiting approval (their tax isn't posted);
- ``exceptions`` (blocker) — open critical findings of the exceptions engine (K-09);
  ``exception_warnings`` (warning) — its open warnings;
- ``tie_out`` (blocker) — the return doesn't tie to its control accounts
  (``return_tieout.tie_out``, G-04-T04);
- ``changed`` (warning) — a draft return whose lines the books now put differently
  (recalculate it);
- ``earlier_unfiled`` (warning) — earlier periods of the registration not filed yet.

Counts are of the organisation's records (inside its context, RLS); a module the organisation
doesn't use simply has nothing to count.
"""

from __future__ import annotations

from typing import Any

BLOCKER = "blocker"
WARNING = "warning"


def _alive(rows: Any) -> Any:
    try:
        rows.model._meta.get_field("deleted_at")
    except Exception:  # noqa: BLE001 - a model without soft delete
        return rows
    return rows.filter(deleted_at__isnull=True)


def _count(app: str, model: str, **lookup: Any) -> int:
    from django.apps import apps

    try:
        found = apps.get_model(app, model)
    except LookupError:
        return 0
    return int(_alive(found.objects.filter(**lookup)).count())


def checklist(period: Any, tax_return: Any = None) -> dict[str, Any]:
    """The period's ready-to-file checklist (module docstring)."""
    from django.utils.translation import gettext as _

    from numo9.tenancy.context import org_context

    from .models import FilingPeriod, PeriodStatus, ReturnStatus
    from .return_tieout import tie_out

    org = period.organisation
    base = f"/o/{org.public_id}"
    span = {"date__gte": period.start, "date__lte": period.end}
    pending = ("draft", "awaiting_approval")
    with org_context(org):
        uncoded = _count("banking", "StatementLine", status="uncoded", **span)
        invoices = _count("sales", "Invoice", status__in=pending, **span)
        bills = _count("purchases", "Bill", status__in=pending, **span)
        critical = _count("assurance", "ExceptionFinding", status="open", severity="critical")
        warnings = _count("assurance", "ExceptionFinding", status="open", severity="warning")
        earlier = FilingPeriod.objects.filter(
            registration_id=period.registration_id, end__lt=period.start
        ).exclude(status__in=(PeriodStatus.FILED, PeriodStatus.PAID))
        unfiled = earlier.count()
    ties = tie_out(period)
    changed = 0
    if tax_return is not None and tax_return.status == ReturnStatus.DRAFT:
        from .returns import computed_lines

        stored = tax_return.lines or {}
        with org_context(org):
            fresh = computed_lines(tax_return)
        changed = sum(
            1 for k, v in fresh.items() if k != "entries" and str(stored.get(k, "0.00")) != v
        )
    items = [
        (
            "bank_uncoded",
            BLOCKER,
            uncoded,
            _("Bank statement lines in the period not coded"),
            f"{base}/banking",
        ),
        (
            "draft_invoices",
            BLOCKER,
            invoices,
            _("Draft or unapproved invoices dated in the period"),
            f"{base}/sales/invoices?status=draft",
        ),
        (
            "draft_bills",
            BLOCKER,
            bills,
            _("Draft or unapproved bills dated in the period"),
            f"{base}/purchases/bills?status=draft",
        ),
        (
            "exceptions",
            BLOCKER,
            critical,
            _("Open critical exceptions"),
            f"{base}/accounting/assurance",
        ),
        (
            "tie_out",
            BLOCKER,
            0 if ties["ties"] else 1,
            _("The return doesn't tie to its control accounts"),
            "",
        ),
        (
            "exception_warnings",
            WARNING,
            warnings,
            _("Open exception warnings"),
            f"{base}/accounting/assurance",
        ),
        (
            "changed",
            WARNING,
            changed,
            _("Lines changed in the books since the return was calculated"),
            "",
        ),
        (
            "earlier_unfiled",
            WARNING,
            unfiled,
            _("Earlier periods of this registration not filed"),
            "",
        ),
    ]
    rows = [
        {
            "code": code,
            "severity": severity,
            "ok": count == 0,
            "count": count,
            "label": str(label),
            "url": url,
        }
        for code, severity, count, label, url in items
    ]
    return {
        "ready": all(r["ok"] for r in rows if r["severity"] == BLOCKER),
        "items": rows,
        "difference": ties["difference"],
    }

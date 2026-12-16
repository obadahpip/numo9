"""Issue year-end slips to employees (N-08-T18): self-service + email, the year locked.

``issue(slip_year, user)`` — only a **generated** (or amended) year: generating locked the slips
(``SlipYear`` status machine — a generated year can't be reopened or rebuilt, a change is an
amendment, N-08-T19), so what is issued is what was filed. Refused otherwise
(``yearend.issue.not_generated``). Under a row lock on the slip year, in one transaction:

1. every current T4 / T4A slip whose holder is a **worker** (T4s; a contractor's T4A) and that
   has no issue yet gets a ``SlipIssue``: the boxes as filed, the employee copy PDF
   (``pdf.render_slip_pdf`` in the employee's language, N-08-T17) stored in A-06 object storage
   under the organisation's prefix. An amended slip replaces the issue of the slip it amends (the
   old one is kept, not current); a slip cancelled after it was issued leaves no current issue;
2. the RL-1 of each Québec employee (``rl1.rl1_export``, N-08-T16 — no ``Slip`` row) is issued
   with its boxes (no PDF: Revenu Québec prescribes its own RL-1 forms); issued again, as amended,
   only when its boxes changed;
3. audited ``yearend.slip_year.issued`` with the counts.

Then each employee with an email address gets **one** email for the slips just issued to them
(``email/yearend_slips`` in their language, the PDFs attached from storage, from the
organisation's verified sending domain — A-07 ``queue_email``); ``emailed_at`` is set once, so an
issue is never emailed twice. Running ``issue`` again issues only what is new (amendments, a
changed RL-1): safe to repeat.

Self-service (M-06) shows the employee's current issues: ``issued_slips(worker)`` and
``slip_link(issue, download)`` are registered as ``numo9.people.me_api.register_slip_source`` /
``register_slip_pdf`` in ``YearendConfig.ready``.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, QuerySet
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .audit import event
from .models import (
    IssuedSlipType,
    ReportType,
    Slip,
    SlipIssue,
    SlipType,
    SlipYear,
    SlipYearStatus,
    YearendError,
)

ISSUABLE = frozenset({SlipYearStatus.GENERATED, SlipYearStatus.AMENDED})
EMAIL_KIND = "yearend.slips_issued"
TEMPLATE = "yearend_slips"


@dataclass
class IssueResult:
    issued: list[SlipIssue] = field(default_factory=list)
    withdrawn: int = 0
    emailed: int = 0
    no_email: int = 0

    def as_json(self) -> dict[str, Any]:
        counts: dict[str, int] = defaultdict(int)
        for row in self.issued:
            counts[row.slip_type] += 1
        return {
            "issued": len(self.issued),
            "by_type": dict(counts),
            "withdrawn": self.withdrawn,
            "employees": len({row.worker_id for row in self.issued}),
            "emailed": self.emailed,
            "no_email": self.no_email,
        }


def _issued() -> Exists:
    """The slip already has an issue."""
    return Exists(SlipIssue.objects.filter(slip=OuterRef("pk"), deleted_at__isnull=True))


def _user(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _language(worker: Any) -> str:
    from numo9.notifications.templating import normalise_language

    return normalise_language(getattr(worker, "language", "") or "en-ca")


def _current_issue(year: SlipYear, worker_id: Any, slip_type: str, province: str) -> Any:
    return (
        SlipIssue.objects.select_for_update()
        .filter(
            slip_year=year,
            worker_id=worker_id,
            slip_type=slip_type,
            province=province,
            is_current=True,
            deleted_at__isnull=True,
        )
        .first()
    )


def _retire(previous: SlipIssue | None) -> None:
    if previous is not None:
        previous.is_current = False
        previous.save(update_fields=["is_current", "updated_at"])


def _store(row: SlipIssue, pdf: bytes, name: str) -> None:
    from numo9.files.storage import new_key, put_bytes

    key = new_key(row.organisation, name)
    put_bytes(key, pdf, "application/pdf")
    row.file_key, row.file_name = key, name
    row.size, row.sha256 = len(pdf), hashlib.sha256(pdf).hexdigest()


def _issue_slip(year: SlipYear, slip: Slip, user: Any) -> tuple[SlipIssue | None, int]:
    from .pdf import language_for, render_slip_pdf

    previous = _current_issue(year, slip.worker_id, slip.slip_type, slip.province or "")
    if slip.report_type == ReportType.CANCELLED:
        _retire(previous)
        return None, 1 if previous is not None else 0
    _retire(previous)
    language = language_for(slip)
    rendered = render_slip_pdf(slip, language)
    row = SlipIssue(
        organisation=year.organisation,
        slip_year=year,
        worker=slip.worker,
        slip=slip,
        slip_type=slip.slip_type,
        report_type=slip.report_type,
        province=slip.province or "",
        boxes=dict(slip.boxes or {}),
        language=_language(slip.worker) if slip.worker else language,
        replaces=previous,
        created_by=user,
    )
    _store(row, rendered.pdf, rendered.file_name)
    row.save()
    return row, 0


def _issue_rl1(year: SlipYear, user: Any) -> tuple[list[SlipIssue], int]:
    from .rl1 import rl1_export

    issued: list[SlipIssue] = []
    seen: set[int] = set()
    for rl1 in rl1_export(year.organisation, year.tax_year).rows:
        worker = rl1.worker
        seen.add(worker.pk)
        boxes = {code: f"{amount:.2f}" for code, amount in rl1.boxes.items()}
        previous = _current_issue(year, worker.pk, IssuedSlipType.RL1, "QC")
        if previous is not None and previous.boxes == boxes:
            continue
        _retire(previous)
        row = SlipIssue(
            organisation=year.organisation,
            slip_year=year,
            worker=worker,
            slip_type=IssuedSlipType.RL1,
            report_type=ReportType.AMENDED if previous is not None else ReportType.ORIGINAL,
            province="QC",
            boxes=boxes,
            language=_language(worker),
            replaces=previous,
            created_by=user,
        )
        row.save()
        issued.append(row)
    stale = SlipIssue.objects.filter(
        slip_year=year, slip_type=IssuedSlipType.RL1, is_current=True, deleted_at__isnull=True
    ).exclude(worker_id__in=seen)
    withdrawn = stale.update(is_current=False, updated_at=timezone.now())
    return issued, withdrawn


def issue(slip_year: SlipYear, user: Any = None) -> IssueResult:
    """Issue the year's slips to its employees (module docstring)."""
    user = _user(user)
    if slip_year.status not in ISSUABLE:
        raise YearendError.on(
            "status",
            _("Generate the year's slips before issuing them to employees."),
            "yearend.issue.not_generated",
        )
    result = IssueResult()
    with org_context(slip_year.organisation), transaction.atomic():
        year = SlipYear.objects.select_for_update().get(pk=slip_year.pk)
        if year.status not in ISSUABLE:  # changed meanwhile
            raise YearendError.on(
                "status",
                _("Generate the year's slips before issuing them to employees."),
                "yearend.issue.not_generated",
            )
        slips = (
            Slip.objects.filter(
                slip_year=year,
                is_current=True,
                deleted_at__isnull=True,
                worker__isnull=False,
                slip_type__in=[SlipType.T4, SlipType.T4A],
            )
            .exclude(_issued())
            .select_related("worker", "organisation", "slip_year")
            .order_by("slip_type", "holder_key", "province", "pk")
        )
        for slip in slips:
            row, withdrawn = _issue_slip(year, slip, user)
            result.withdrawn += withdrawn
            if row is not None:
                result.issued.append(row)
        rl1_rows, withdrawn = _issue_rl1(year, user)
        result.issued += rl1_rows
        result.withdrawn += withdrawn
        event(
            "yearend.slip_year.issued",
            year,
            meta={"tax_year": year.tax_year, **result.as_json()},
            user=user,
        )
    email_issues(result)
    _notify_issued(result)
    return result


def _notify_issued(result: IssueResult) -> None:
    """Y-03-T23: each employee told in the app / on their phone (once per issue)."""
    from numo9.people.self_service_notices import slips_issued

    slips_issued(result.issued)


# ---- email ---------------------------------------------------------------------------------------


def self_service_link(organisation: Any) -> str:
    return f"{settings.FRONTEND_URL}/o/{organisation.public_id}/me/slips"


def _slip_label(row: SlipIssue) -> str:
    return str(IssuedSlipType(row.slip_type).label)


def email_issues(result: IssueResult) -> IssueResult:
    """One email per employee for the slips just issued to them, once (module docstring)."""
    by_worker: dict[int, list[SlipIssue]] = defaultdict(list)
    for row in result.issued:
        by_worker[row.worker_id].append(row)
    for rows in by_worker.values():
        sent = email_worker(rows)
        if sent is None:
            result.no_email += 1 if not (rows[0].worker.email or "").strip() else 0
        else:
            result.emailed += 1
    return result


def email_worker(rows: list[SlipIssue]) -> Any:
    """Email one employee their newly issued slips; the ``EmailMessage`` or ``None`` (no address,
    or every issue already emailed)."""
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email
    from numo9.people.worker_users import user_of

    if not rows:
        return None
    organisation = rows[0].organisation
    worker = rows[0].worker
    address = (worker.email or "").strip()
    if not address:
        return None
    with org_context(organisation), transaction.atomic():
        fresh = list(
            SlipIssue.objects.select_for_update()
            .filter(pk__in=[r.pk for r in rows], emailed_at__isnull=True, is_current=True)
            .select_related("slip_year")
            .order_by("slip_type", "province", "pk")
        )
        if not fresh:
            return None
        language = _language(worker)
        tax_year = fresh[0].slip_year.tax_year
        with translation.override(language):
            labels = [_slip_label(r) for r in fresh]
        email = render_email(
            TEMPLATE,
            {
                "first_name": worker.preferred_name or worker.legal_first_name,
                "tax_year": tax_year,
                "slips": labels,
                "amended": any(r.report_type == ReportType.AMENDED for r in fresh),
                "has_rl1": any(r.slip_type == IssuedSlipType.RL1 for r in fresh),
                "has_pdf": any(r.file_key for r in fresh),
                "link": self_service_link(organisation) if user_of(worker) is not None else "",
            },
            language=language,
            organisation=organisation,
        )
        message = queue_email(
            address,
            email.subject,
            email.text,
            html=email.html,
            organisation=organisation,
            recipient=user_of(worker),
            kind=EMAIL_KIND,
            language=email.language,
            metadata={"tax_year": tax_year, "issues": [str(r.public_id) for r in fresh]},
            attachments=[
                {"key": r.file_key, "filename": r.file_name, "content_type": "application/pdf"}
                for r in fresh
                if r.file_key
            ],
        )
        now = timezone.now()
        SlipIssue.objects.filter(pk__in=[r.pk for r in fresh]).update(
            emailed_at=now, email=message, updated_at=now
        )
        return message


# ---- self-service (M-06 seams) -------------------------------------------------------------------


def issued_slips(worker: Any) -> QuerySet[SlipIssue]:
    """The slips an employee sees in self-service: their current issues (never another
    employee's, never a slip that wasn't issued, never a cancelled one)."""
    return SlipIssue.objects.filter(worker=worker, is_current=True, deleted_at__isnull=True)


def slip_link(row: SlipIssue, download: bool = True) -> dict[str, Any] | None:
    """A 5-minute signed URL of an issued slip's PDF (``None`` for an RL-1: no PDF)."""
    from numo9.files.storage import check_key, signed_key_url

    if not row.file_key:
        return None
    check_key(row.organisation, row.file_key)
    signed = signed_key_url(
        row.file_key, name=row.file_name, mime="application/pdf", download=download
    )
    return {"url": signed.url, "expires_at": signed.expires_at.isoformat(), "name": row.file_name}


def issue_summary(slip_year: SlipYear | None) -> dict[str, Any]:
    """What the year-end hub shows about issuing (``hub.overview``)."""
    if slip_year is None:
        return {"can_issue": False, "issued": 0, "employees": 0, "to_issue": 0, "last": None}
    current = SlipIssue.objects.filter(
        slip_year=slip_year, is_current=True, deleted_at__isnull=True
    )
    to_issue = (
        Slip.objects.filter(
            slip_year=slip_year,
            is_current=True,
            deleted_at__isnull=True,
            worker__isnull=False,
            slip_type__in=[SlipType.T4, SlipType.T4A],
        )
        .exclude(report_type=ReportType.CANCELLED)
        .exclude(_issued())
        .count()
    )
    last = (
        SlipIssue.objects.filter(slip_year=slip_year, deleted_at__isnull=True)
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    return {
        "can_issue": slip_year.status in ISSUABLE,
        "issued": current.count(),
        "employees": current.values("worker_id").distinct().count(),
        "emailed": current.filter(emailed_at__isnull=False).count(),
        "to_issue": to_issue,
        "last": last.isoformat() if last else None,
    }


__all__ = [
    "EMAIL_KIND",
    "IssueResult",
    "email_issues",
    "issue",
    "issue_summary",
    "issued_slips",
    "slip_link",
]

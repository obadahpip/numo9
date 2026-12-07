"""Document requests (O-03): the request service.

- ``create_request(practice, organisation, user=…, template=…, items=…)`` (O-03-T05) — a draft
  request for an organisation the practice serves and the user may access
  (``practice.request.not_served``); items from the template (due = today + the item's offset,
  else the request's due date) unless the builder sends its own list; ``REQ-0001``… numbers per
  practice under a row lock of the practice's settings. ``replace_items`` rewrites a draft's
  items (order = list order); a sent request's items no longer change (``practice.request.locked``).
- ``send(request, user=…)`` — draft → sent: needs items (``practice.request.no_items``) and an
  owner of the organisation to answer it (``practice.request.no_owner`` — the builder prompts to
  invite one, A-02); every owner gets the ``document_request_sent`` email in their language.
- the **item state machine** (``ITEM_ALLOWED``): pending → uploaded / na; uploaded → uploaded
  (a replacement) / accepted / rejected / na; rejected → uploaded / na; na → pending / rejected;
  accepted → rejected. Only a sent request's items move (``practice.request.closed``); staff-only
  moves (accept, reject, reopen) are checked by the caller's permission and here
  (``practice.request.staff_only``); accepting needs a file that passed the virus scan
  (``practice.request.not_scanned``) and a reviewer other than the person who uploaded it
  (``practice.request.own_upload``); a rejection needs a comment, not applicable a reason.
- ``progress(request)`` — counts per status and the completion percentage: required items
  accepted or not applicable over required items (all items when none is required).
- **close rule** (``close_if_complete``, after every item move): a sent request whose required
  items (all items when none is required) are all accepted or not applicable becomes completed.
- ``cancel(request, user=…, reason=…)`` — draft / sent → cancelled, with a reason.

- ``link_document(item, document, user=…)`` (O-03-T03) — attach an A-06 document of the requested
  organisation to an item: a new version on the item (the earlier file is kept, ``replaced_at``),
  and the request's period / tax year copied onto the document (gap 32: requested documents land
  tagged) with the tags ``document-request`` and the request number. A document of another
  organisation is refused (``practice.request.foreign_document``); the same document twice on one
  item is returned as it is (``duplicate``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.files.models import TAGS_PER_DOCUMENT, Document, DocumentStatus, normalise_tags
from numo9.tenancy.context import practice_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole, Practice

from .engagements import may_work_on
from .models import (
    DocumentRequest,
    DocumentRequestItem,
    DocumentRequestItemStatus,
    DocumentRequestStatus,
    DocumentRequestTemplate,
    DocumentRequestTemplateItem,
    DocumentRequestUpload,
    Engagement,
    PracticeSettings,
)
from .settings import settings_for

Item = DocumentRequestItemStatus
Status = DocumentRequestStatus

REQUEST_TAG = "document-request"


def _refuse(message: str, code: str, field: str = "non_field_errors") -> ValidationError:
    return ValidationError({field: [ValidationError(message, code=code)]})


def tag_document(document: Document, item: DocumentRequestItem) -> None:
    """The request's period and tax year onto the document, plus its request tags."""
    request = item.request
    changed: list[str] = []
    if request.period and document.period != request.period:
        document.period = request.period
        changed.append("period")
    if request.tax_year and document.tax_year != request.tax_year:
        document.tax_year = request.tax_year
        changed.append("tax_year")
    tags = normalise_tags([*document.tags, REQUEST_TAG, request.number])[:TAGS_PER_DOCUMENT]
    if tags != list(document.tags):
        document.tags = tags
        changed.append("tags")
    if changed:
        document.save(update_fields=[*changed, "updated_at"])


def current_upload(item: DocumentRequestItem) -> DocumentRequestUpload | None:
    """The item's latest file (not replaced), if any."""
    found: DocumentRequestUpload | None = (
        DocumentRequestUpload._base_manager.filter(item=item, replaced_at__isnull=True)
        .select_related("document", "uploaded_by")
        .order_by("-version")
        .first()
    )
    return found


def link_document(
    item: DocumentRequestItem, document: Document, *, user: Any = None, duplicate: bool = False
) -> tuple[DocumentRequestUpload, bool]:
    """Attach ``document`` to ``item`` as its newest version. Returns ``(upload, created)`` —
    ``created`` is False when the document already was on the item (nothing changes)."""
    request = item.request
    if document.organisation_id != request.organisation_id:
        raise _refuse(
            _("This file belongs to another organisation."),
            "practice.request.foreign_document",
            "document",
        )
    with transaction.atomic():
        DocumentRequestItem._base_manager.select_for_update().filter(pk=item.pk).first()
        uploads = DocumentRequestUpload._base_manager.filter(item=item)
        existing = uploads.filter(document=document).first()
        if existing is not None:
            return existing, False
        latest = uploads.order_by("-version").first()
        for previous in uploads.filter(replaced_at__isnull=True):
            previous.replaced_at = timezone.now()
            previous.save(update_fields=["replaced_at", "updated_at"])
        upload = DocumentRequestUpload(
            practice_id=item.practice_id,
            item=item,
            document=document,
            uploaded_by=user if getattr(user, "is_authenticated", False) else None,
            version=(latest.version + 1) if latest else 1,
            duplicate=duplicate,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        upload.save()
        tag_document(document, item)
    return upload, True


# ---- audit (O-03-T14) ---------------------------------------------------------------------------


def audit(action: str, request: DocumentRequest, *, user: Any = None, **meta: Any) -> None:
    """One audit event of the request in the requested organisation's log (and the practice's):
    ``practice.request.<action>`` — created, sent, cancelled, completed, item_uploaded,
    item_accepted, item_rejected, item_not_applicable, item_reopened, reminder_sent."""
    from numo9.audit.service import record

    record(
        f"practice.request.{action}",
        obj=request,
        organisation=request.organisation,
        practice=request.practice,
        actor=user,
        meta={"number": request.number, **meta},
    )


def _audit_item(action: str, item: DocumentRequestItem, user: Any, **meta: Any) -> None:
    audit(action, item.request, user=user, item=str(item.public_id), label=item.label, **meta)


# ---- creating and editing (O-03-T05) ------------------------------------------------------------


@dataclass(frozen=True)
class ItemInput:
    label: str
    label_fr: str = ""
    description: str = ""
    required: bool = True
    due_date: dt.date | None = None


def next_number(practice: Practice) -> str:
    """``REQ-0001``… — the next request number of the practice (call inside a transaction)."""
    settings_for(practice)
    PracticeSettings.objects.for_practice(practice).select_for_update().get()
    numbers = DocumentRequest._base_manager.filter(practice=practice).values_list(
        "number", flat=True
    )
    highest = max(
        (int(n[4:]) for n in numbers if n.startswith("REQ-") and n[4:].isdigit()), default=0
    )
    return f"REQ-{highest + 1:04d}"


def from_template(
    template: DocumentRequestTemplate, today: dt.date, due_date: dt.date | None = None
) -> list[ItemInput]:
    rows = DocumentRequestTemplateItem._base_manager.filter(template=template).order_by(
        "position", "id"
    )
    return [
        ItemInput(
            label=row.label,
            label_fr=row.label_fr,
            description=row.description,
            required=row.required,
            due_date=(today + dt.timedelta(days=row.due_offset_days))
            if row.due_offset_days is not None
            else due_date,
        )
        for row in rows
    ]


def _clean_items(items: Iterable[ItemInput]) -> list[ItemInput]:
    cleaned: list[ItemInput] = []
    for item in items:
        label = " ".join((item.label or "").split())
        if not label:
            raise _refuse(_("Every item needs a label."), "practice.request.item_label", "items")
        cleaned.append(
            ItemInput(
                label=label[:200],
                label_fr=" ".join((item.label_fr or "").split())[:200],
                description=(item.description or "").strip()[:500],
                required=bool(item.required),
                due_date=item.due_date,
            )
        )
    return cleaned


def _write_items(request: DocumentRequest, items: list[ItemInput], user: Any) -> None:
    for position, item in enumerate(items, start=1):
        DocumentRequestItem(
            practice_id=request.practice_id,
            request=request,
            position=position,
            label=item.label,
            label_fr=item.label_fr,
            description=item.description,
            required=item.required,
            due_date=item.due_date,
            created_by=user,
        ).save()


def create_request(
    practice: Practice,
    organisation: Organisation,
    *,
    user: Any = None,
    title: str = "",
    template: DocumentRequestTemplate | None = None,
    items: Iterable[ItemInput] | None = None,
    engagement: Engagement | None = None,
    tax_year: int | None = None,
    period: str = "",
    due_date: dt.date | None = None,
    message: str = "",
    source_key: str = "",
    today: dt.date | None = None,
) -> DocumentRequest:
    """A draft request (see the module docstring)."""
    if user is not None and not may_work_on(practice, user, organisation):
        raise _refuse(
            _("Choose an organisation the practice serves and you work on."),
            "practice.request.not_served",
            "organisation",
        )
    if template is not None and template.practice_id != practice.pk:
        raise _refuse(_("Choose one of the practice's templates."), "practice.template", "template")
    if engagement is not None and (
        engagement.practice_id != practice.pk or engagement.organisation_id != organisation.pk
    ):
        raise _refuse(
            _("Choose an engagement of this organisation."),
            "practice.request.engagement",
            "engagement",
        )
    today = today or timezone.localdate()
    if items is None:
        items = from_template(template, today, due_date) if template is not None else []
    cleaned = _clean_items(items)
    title = " ".join((title or "").split()) or (
        f"{template.name} {tax_year}".strip() if template is not None else _("Documents")
    )
    with transaction.atomic():
        request = DocumentRequest(
            practice=practice,
            organisation=organisation,
            number=next_number(practice),
            title=title[:200],
            template=template,
            engagement=engagement,
            tax_year=tax_year,
            period=(period or "").strip(),
            due_date=due_date,
            message=(message or "").strip(),
            source_key=source_key,
            created_by=user,
        )
        with practice_context(practice):
            request.full_clean(exclude=["practice", "created_by", "organisation", "number"])
        request.save()
        _write_items(request, cleaned, user)
        audit("created", request, user=user, items=len(cleaned), source=source_key)
    return request


def _locked_unless_draft(request: DocumentRequest) -> None:
    if request.status != Status.DRAFT:
        raise _refuse(
            _("Only a draft request's items can change."), "practice.request.locked", "items"
        )


def replace_items(
    request: DocumentRequest, items: Iterable[ItemInput], *, user: Any = None
) -> None:
    """Rewrite a draft's items in the given order."""
    _locked_unless_draft(request)
    cleaned = _clean_items(items)
    with transaction.atomic():
        DocumentRequestItem._base_manager.filter(request=request).delete()
        _write_items(request, cleaned, user)


def items_of(request: DocumentRequest) -> list[DocumentRequestItem]:
    return list(
        DocumentRequestItem._base_manager.filter(request=request).order_by("position", "id")
    )


# ---- progress and the close rule ----------------------------------------------------------------

DONE = frozenset({Item.ACCEPTED, Item.NA})


def progress(
    request: DocumentRequest, items: list[DocumentRequestItem] | None = None
) -> dict[str, int]:
    rows = items if items is not None else items_of(request)
    counts = dict.fromkeys(Item.values, 0)
    for row in rows:
        counts[row.status] += 1
    required = [r for r in rows if r.required]
    basis = required or rows
    done = sum(1 for r in basis if r.status in DONE)
    return {
        "total": len(rows),
        "required": len(required),
        "done": sum(1 for r in rows if r.status in DONE),
        "required_done": sum(1 for r in required if r.status in DONE),
        "percent": round(100 * done / len(basis)) if basis else 0,
        **counts,
    }


def is_complete(request: DocumentRequest, items: list[DocumentRequestItem] | None = None) -> bool:
    rows = items if items is not None else items_of(request)
    basis = [r for r in rows if r.required] or rows
    return bool(basis) and all(r.status in DONE for r in basis)


#: ``hook(request)`` once a request completes (O-03-T14 search / audit, O-05 feed).
COMPLETED_HOOKS: list[Callable[[DocumentRequest], None]] = []


def close_if_complete(request: DocumentRequest, *, user: Any = None) -> bool:
    """Complete a sent request whose required items are all accepted or not applicable."""
    if request.status != Status.SENT or not is_complete(request):
        return False
    request.status = Status.COMPLETED
    request.completed_at = timezone.now()
    request.save(update_fields=["status", "completed_at", "updated_at"])
    audit("completed", request, user=user)
    for hook in COMPLETED_HOOKS:
        hook(request)
    return True


# ---- sending ------------------------------------------------------------------------------------


def owners(organisation: Organisation) -> list[Any]:
    """The people who answer a request: the organisation's owners."""
    return [
        m.user
        for m in OrganisationMember.objects.filter(
            organisation=organisation, role=OrganisationRole.OWNER, user__is_active=True
        ).select_related("user")
    ]


def _language(user: Any) -> str:
    return "fr-ca" if str(getattr(user, "locale", "")).lower().startswith("fr") else "en-ca"


def portal_link(request: DocumentRequest) -> str:
    base = str(getattr(settings, "FRONTEND_URL", "") or "").rstrip("/")
    return f"{base}/o/{request.organisation.public_id}/document-requests/{request.public_id}"


def email(template: str, user: Any, request: DocumentRequest, kind: str, **extra: Any) -> None:
    """One email about ``request`` to ``user``, in their language (A-07, after commit) — unless
    the person turned these emails off (A-07 preference hooks: the portal's per-event choices,
    O-05-T17)."""
    from numo9.notifications.mail import queue_email
    from numo9.notifications.services import event_allows
    from numo9.notifications.templating import render_email

    if not event_allows(user, kind, "email", request.organisation):
        return

    language = _language(user)
    rows = items_of(request)
    open_items = [r.label_in(language) for r in rows if r.status in (Item.PENDING, Item.REJECTED)]
    context = {
        "first_name": str(user.name or user.email).split(" ")[0],
        "practice": request.practice.name,
        "organisation": request.organisation.name,
        "title": request.title,
        "number": request.number,
        "due_date": request.due_date.isoformat() if request.due_date else "",
        "message": request.message,
        "items": [r.label_in(language) for r in rows],
        "open_items": open_items,
        "link": portal_link(request),
        **extra,
    }
    rendered = render_email(template, context, language=language)
    queue_email(
        user.email,
        rendered.subject,
        rendered.text,
        html=rendered.html,
        recipient=user,
        kind=kind,
        language=language,
    )


def send(request: DocumentRequest, *, user: Any = None) -> list[Any]:
    """Draft → sent; returns the owners told."""
    if request.status != Status.DRAFT:
        raise _refuse(_("This request was already sent."), "practice.request.not_draft", "status")
    if not items_of(request):
        raise _refuse(
            _("Add at least one item before sending."), "practice.request.no_items", "items"
        )
    recipients = owners(request.organisation)
    if not recipients:
        raise _refuse(
            _("%(organisation)s has no owner to answer the request yet: invite the owner first.")
            % {"organisation": request.organisation.name},
            "practice.request.no_owner",
            "organisation",
        )
    with transaction.atomic():
        request.status = Status.SENT
        request.sent_at = timezone.now()
        request.sent_by = user if getattr(user, "is_authenticated", False) else None
        request.save(update_fields=["status", "sent_at", "sent_by", "updated_at"])
        for person in recipients:
            email("document_request_sent", person, request, "practice.request.sent")
        audit("sent", request, user=user, recipients=len(recipients))
    return recipients


def cancel(request: DocumentRequest, *, user: Any = None, reason: str = "") -> None:
    reason = (reason or "").strip()
    if request.status not in (Status.DRAFT, Status.SENT):
        raise _refuse(
            _("A completed or cancelled request can't be cancelled."),
            "practice.request.closed",
            "status",
        )
    if not reason:
        raise _refuse(_("Say why the request is cancelled."), "practice.request.reason", "reason")
    request.status = Status.CANCELLED
    request.cancelled_at = timezone.now()
    request.cancelled_reason = reason[:1000]
    request.save(update_fields=["status", "cancelled_at", "cancelled_reason", "updated_at"])
    audit("cancelled", request, user=user, reason=request.cancelled_reason)


# ---- the item state machine ---------------------------------------------------------------------

ITEM_ALLOWED: dict[str, frozenset[str]] = {
    Item.PENDING: frozenset({Item.UPLOADED, Item.NA}),
    Item.UPLOADED: frozenset({Item.UPLOADED, Item.ACCEPTED, Item.REJECTED, Item.NA}),
    Item.REJECTED: frozenset({Item.UPLOADED, Item.NA}),
    Item.NA: frozenset({Item.PENDING, Item.REJECTED}),
    Item.ACCEPTED: frozenset({Item.REJECTED}),
}
#: Moves only practice staff make (review): the client uploads and marks not applicable.
STAFF_ONLY: frozenset[str] = frozenset({Item.ACCEPTED, Item.REJECTED, Item.PENDING})


class InvalidItemMove(ValidationError):
    def __init__(self, message: str, code: str, allowed: Iterable[str] = ()) -> None:
        super().__init__(message, code=code)
        self.allowed = sorted(allowed)


def _check_move(item: DocumentRequestItem, to: str, *, staff: bool) -> None:
    if item.request.status != Status.SENT:
        raise InvalidItemMove(
            _("Only a sent request's items can change."), "practice.request.closed"
        )
    allowed = ITEM_ALLOWED.get(item.status, frozenset())
    if to not in allowed:
        raise InvalidItemMove(
            _("“%(label)s” can't go from %(from)s to %(to)s.")
            % {
                "label": item.label,
                "from": Item(item.status).label,
                "to": Item(to).label if to in Item.values else to,
            },
            "practice.request.invalid_move",
            allowed,
        )
    if to in STAFF_ONLY and not staff:
        raise InvalidItemMove(
            _("Only your accountant can do that."), "practice.request.staff_only", allowed
        )


def _locked_item(item: DocumentRequestItem) -> DocumentRequestItem:
    row = (
        DocumentRequestItem._base_manager.select_for_update()
        .select_related("request")
        .get(pk=item.pk)
    )
    DocumentRequest._base_manager.select_for_update().filter(pk=row.request_id).first()
    row.request.refresh_from_db()
    return row


def _moved(item: DocumentRequestItem, fields: list[str], user: Any) -> DocumentRequestItem:
    item.save(update_fields=[*fields, "updated_at"])
    close_if_complete(item.request, user=user)
    return item


def upload_received(
    item: DocumentRequestItem, document: Document, *, user: Any = None, duplicate: bool = False
) -> tuple[DocumentRequestItem, DocumentRequestUpload, bool]:
    """The client sent a file for ``item`` (first or replacement): linked, item uploaded."""
    with transaction.atomic():
        row = _locked_item(item)
        _check_move(row, Item.UPLOADED, staff=False)
        upload, created = link_document(row, document, user=user, duplicate=duplicate)
        row.status = Item.UPLOADED
        row.review_comment = ""
        row.na_reason = ""
        _audit_item(
            "item_uploaded",
            row,
            user,
            document=str(document.public_id),
            version=upload.version,
            duplicate=duplicate or not created,
        )
        _moved(row, ["status", "review_comment", "na_reason"], user)
    return row, upload, created


def accept(item: DocumentRequestItem, *, user: Any) -> DocumentRequestItem:
    with transaction.atomic():
        row = _locked_item(item)
        _check_move(row, Item.ACCEPTED, staff=True)
        upload = current_upload(row)
        if upload is None or upload.document.status != DocumentStatus.CLEAN:
            raise InvalidItemMove(
                _(
                    "The file is still being checked for viruses (or was quarantined): it can't be "
                    "accepted yet."
                ),
                "practice.request.not_scanned",
            )
        if upload.uploaded_by_id is not None and upload.uploaded_by_id == getattr(user, "pk", None):
            raise InvalidItemMove(
                _("You uploaded this file: someone else must accept it."),
                "practice.request.own_upload",
            )
        row.status = Item.ACCEPTED
        row.review_comment = ""
        row.reviewed_by, row.reviewed_at = user, timezone.now()
        _audit_item("item_accepted", row, user, document=str(upload.document.public_id))
        return _moved(row, ["status", "review_comment", "reviewed_by", "reviewed_at"], user)


def reject(item: DocumentRequestItem, *, user: Any, comment: str) -> DocumentRequestItem:
    comment = (comment or "").strip()
    with transaction.atomic():
        row = _locked_item(item)
        _check_move(row, Item.REJECTED, staff=True)
        if not comment:
            raise _refuse(_("Tell the client what to fix."), "practice.request.comment", "comment")
        row.status = Item.REJECTED
        row.review_comment = comment[:1000]
        row.reviewed_by, row.reviewed_at = user, timezone.now()
        _audit_item("item_rejected", row, user, comment=row.review_comment)
        return _moved(row, ["status", "review_comment", "reviewed_by", "reviewed_at"], user)


def mark_not_applicable(
    item: DocumentRequestItem, *, user: Any, reason: str, staff: bool
) -> DocumentRequestItem:
    reason = (reason or "").strip()
    with transaction.atomic():
        row = _locked_item(item)
        _check_move(row, Item.NA, staff=staff)
        if not reason:
            raise _refuse(
                _("Say why this item doesn't apply."), "practice.request.na_reason", "reason"
            )
        row.status = Item.NA
        row.na_reason = reason[:500]
        fields = ["status", "na_reason"]
        if staff:
            row.reviewed_by, row.reviewed_at = user, timezone.now()
            fields += ["reviewed_by", "reviewed_at"]
        _audit_item("item_not_applicable", row, user, reason=row.na_reason, by_staff=staff)
        return _moved(row, fields, user)


def reopen(item: DocumentRequestItem, *, user: Any) -> DocumentRequestItem:
    """Staff undo a "not applicable": the item is asked for again."""
    with transaction.atomic():
        row = _locked_item(item)
        _check_move(row, Item.PENDING, staff=True)
        row.status = Item.PENDING
        row.na_reason = ""
        _audit_item("item_reopened", row, user)
        return _moved(row, ["status", "na_reason"], user)

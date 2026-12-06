"""Acknowledgements of document versions (M-04-T08).

A document that workers acknowledge is any versioned record of the organisation with a
``public_id`` and a ``version`` (policy versions, M-05-T07; the title is its
``acknowledgement_title``, ``title`` or ``name``). An acknowledgement names the exact version.

- ``request(worker, document, user=None)`` — asks the worker (a pending row with
  ``requested_at``); asking again returns the same row;
- ``acknowledge(worker, document, user, method="self_service", ip=None, user_agent=None)`` —
  records the acknowledgement once: when, by whom, from which IP and device (from the request's
  audit context unless given). In self-service only the worker's own user may acknowledge
  (``hrdocs.ack.not_yours``); HR records a signed paper copy with ``method="recorded"``. A
  version replaced by a newer one can't be acknowledged any more (``hrdocs.ack.superseded``);
  acknowledging twice returns the first acknowledgement (a double click changes nothing);
- ``acknowledgements_of(document)`` — the rows of one version;
- ``document_ref(document)`` — ``(document_type, document_id, version, title)``.

The worker's user is found by ``numo9.leave.routing.user_for_worker`` (the M-06 seam: the worker's
email among the organisation's members) until self-service links them.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import Acknowledgement, AcknowledgementMethod, AcknowledgementStatus, HrDocsError


def document_ref(document: Any) -> tuple[str, uuid.UUID, int, str]:
    title = (
        getattr(document, "acknowledgement_title", None)
        or getattr(document, "title", None)
        or getattr(document, "name", None)
        or str(document)
    )
    return (
        str(document._meta.label),
        document.public_id,
        int(document.version),
        str(title)[:200],
    )


def acknowledgements_of(document: Any) -> models.QuerySet[Acknowledgement]:
    kind, public_id, _version, _title = document_ref(document)
    return Acknowledgement.objects.filter(
        document_type=kind, document_id=public_id, deleted_at__isnull=True
    )


def _row(worker: Any, document: Any) -> Acknowledgement | None:
    kind, public_id, _version, _title = document_ref(document)
    found: Acknowledgement | None = (
        Acknowledgement.objects.select_for_update()
        .filter(worker=worker, document_type=kind, document_id=public_id, deleted_at__isnull=True)
        .first()
    )
    return found


def _new(worker: Any, document: Any, user: Any) -> Acknowledgement:
    kind, public_id, version, title = document_ref(document)
    row = Acknowledgement(
        organisation_id=worker.organisation_id,
        worker=worker,
        document_type=kind,
        document_id=public_id,
        document_version=version,
        document_title=title,
    )
    if getattr(user, "is_authenticated", False):
        row.created_by = user
    return row


@transaction.atomic
def request(worker: Any, document: Any, user: Any = None) -> Acknowledgement:
    row = _row(worker, document)
    if row is not None:
        return row
    row = _new(worker, document, user)
    row.requested_at = timezone.now()
    row.save()
    return row


@transaction.atomic
def acknowledge(
    worker: Any,
    document: Any,
    user: Any,
    *,
    method: str = AcknowledgementMethod.SELF_SERVICE,
    ip: str | None = None,
    user_agent: str | None = None,
) -> Acknowledgement:
    from numo9.audit.context import current_actor, normalise_ip
    from numo9.leave.routing import user_for_worker

    if not getattr(user, "is_authenticated", False):
        raise HrDocsError.on(
            "acknowledged_by", _("Sign in to acknowledge."), "hrdocs.ack.user_required"
        )
    if method not in AcknowledgementMethod.values:
        raise HrDocsError.on("method", _("Choose how it was acknowledged."), "hrdocs.ack.method")
    if method == AcknowledgementMethod.SELF_SERVICE and user_for_worker(worker) != user:
        raise HrDocsError.on(
            "acknowledged_by",
            _("Only %(name)s can acknowledge this in self-service.")
            % {"name": worker.display_name},
            "hrdocs.ack.not_yours",
        )
    row = _row(worker, document) or _new(worker, document, user)
    if row.status == AcknowledgementStatus.ACKNOWLEDGED:
        return row
    if row.status == AcknowledgementStatus.SUPERSEDED:
        raise HrDocsError.on(
            "document",
            _("A newer version replaced this one: acknowledge the current version."),
            "hrdocs.ack.superseded",
        )
    actor = current_actor()
    row.status = AcknowledgementStatus.ACKNOWLEDGED
    row.acknowledged_at = timezone.now()
    row.acknowledged_by = user
    row.method = method
    row.ip_address = normalise_ip(ip) if ip is not None else actor.ip
    row.user_agent = (user_agent if user_agent is not None else actor.user_agent)[:300]
    row.save()
    return row

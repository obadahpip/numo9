"""Document requests in the global search (O-03-T14, A-09).

A request sent to an organisation is found in **that organisation's** search (its people — the
owner in the portal — and the practice staff working in it) by its number (exact and prefix:
"REQ-0007", "REQ-"), its title, the practice's name and the labels of its items; it opens the
client's checklist ``/o/<org>/document-requests/<id>``. Drafts and cancelled requests are not
findable (the client never sees them). Needs ``documents.file.view`` and the client portal's
requests feature (``portal.requests.read``). An item's change re-indexes its request.
"""

from __future__ import annotations

from typing import Any

from numo9.search.registry import Doc, register_dependent, register_provider


def request_document(request: Any) -> Doc | None:
    from .models import DocumentRequestItem, DocumentRequestStatus

    if request.status not in (DocumentRequestStatus.SENT, DocumentRequestStatus.COMPLETED):
        return None
    labels = DocumentRequestItem._base_manager.filter(request=request).values_list(
        "label", "label_fr"
    )
    org = request.organisation.public_id
    status = str(DocumentRequestStatus(request.status).label)
    return Doc(
        title=request.title,
        subtitle=" · ".join(p for p in (request.practice.name, status) if p),
        code=request.number,
        body=" ".join(x for pair in labels for x in pair if x),
        url=f"/o/{org}/document-requests/{request.public_id}",
        permission_key="documents.file.view",
        feature_key="portal.requests.read",
        date=request.due_date,
    )


def register() -> None:
    from .models import DocumentRequest, DocumentRequestItem

    register_provider(DocumentRequest, request_document)
    register_dependent(DocumentRequestItem, lambda item: item.request)

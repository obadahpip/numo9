"""Document language frozen at issue, and renditions in another language (X-02-T24, ADR-0021).

- ``freeze(kind, document, contact=…, revision=n)`` — called where a document is **issued**
  (invoice approved → revision 0, invoice revised → revision n, credit note approved, quote
  sent, purchase order approved, statement sent): records rendition 1 with the language the
  ``DocumentLocaleResolver`` gives for its contact at that moment (an invoice revision keeps the
  language of the invoice's first issue). Idempotent.
- ``issue_locales(kind, document, contact=…, revision=n)`` — the language to print in: the frozen
  rendition 1 when the document was issued, otherwise (a draft) the contact's language now. A
  re-print therefore reproduces the issue language even if the contact's language changed since.
- ``regenerate(kind, document, language, …)`` — "Regenerate in other language": a new rendition
  (2, 3…) with the chosen language (``en-ca``, ``fr-ca`` or ``bilingual``); the original is kept.
- ``rendition(kind, document_id, n, revision)`` / ``renditions(…)`` — read them back.

The PDF renderers of each kind (``RENDERERS``) take the rendition's locale; nothing else of the
document changes between renditions.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Max

from numo9.i18n.documents import BILINGUAL, DocumentLocales, document_locales

from .models import ISSUED_LANGUAGES, IssuedDocument, IssuedKind, IssuedSource

ORIGINAL = 1


@contextmanager
def _scope(organisation: Any) -> Iterator[None]:
    """The document's organisation as tenant (kept as is when it already is the active one)."""
    from numo9.tenancy.context import current_org, org_context

    same = getattr(current_org(), "pk", None) == getattr(organisation, "pk", None)
    with nullcontext() if same else org_context(organisation):
        yield


def _source(locales: DocumentLocales) -> str:
    return locales.source if locales.source in IssuedSource.values else IssuedSource.DEFAULT


def rendition(
    kind: str, document_id: Any, number: int = ORIGINAL, revision: int = 0
) -> IssuedDocument | None:
    return IssuedDocument.objects.filter(
        kind=kind, document_id=document_id, revision=revision, rendition=number
    ).first()


def renditions(kind: str, document_id: Any, revision: int | None = None) -> list[IssuedDocument]:
    rows = IssuedDocument.objects.filter(kind=kind, document_id=document_id)
    if revision is not None:
        rows = rows.filter(revision=revision)
    return list(rows.order_by("revision", "rendition"))


def freeze(
    kind: str,
    document: Any,
    *,
    contact: Any = None,
    revision: int = 0,
    user: Any = None,
    locales: DocumentLocales | None = None,
) -> IssuedDocument:
    """Record the issue language of ``document`` (rendition 1); the existing row if any."""
    with _scope(document.organisation):
        return _freeze(
            kind, document, contact=contact, revision=revision, user=user, locales=locales
        )


def _freeze(
    kind: str,
    document: Any,
    *,
    contact: Any,
    revision: int,
    user: Any,
    locales: DocumentLocales | None,
) -> IssuedDocument:
    found = rendition(kind, document.public_id, ORIGINAL, revision)
    if found is not None:
        return found
    if locales is None and revision:
        first = rendition(kind, document.public_id, ORIGINAL, 0)
        if first is not None:  # a revision keeps the invoice's issue language
            locales = DocumentLocales(
                first.language, first.secondary_language or None, IssuedSource.ORIGINAL
            )
    if locales is None:
        contact = contact if contact is not None else getattr(document, "contact", None)
        locales = document_locales(contact, document.organisation)
    row = IssuedDocument(
        organisation=document.organisation,
        kind=kind,
        document_id=document.public_id,
        revision=revision,
        rendition=ORIGINAL,
        language=locales.primary,
        secondary_language=locales.secondary or "",
        source=_source(locales),
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    try:
        with transaction.atomic():
            row.save()
    except IntegrityError:  # frozen by a concurrent issue
        found = rendition(kind, document.public_id, ORIGINAL, revision)
        if found is None:  # pragma: no cover - the conflicting row is the one we read back
            raise
        return found
    return row


def issue_locales(
    kind: str, document: Any, *, contact: Any = None, revision: int = 0
) -> DocumentLocales:
    """The language to print ``document`` in: frozen at issue, else (draft) the contact's now."""
    with _scope(document.organisation):
        frozen = rendition(kind, document.public_id, ORIGINAL, revision)
        if frozen is None and revision:
            frozen = rendition(kind, document.public_id, ORIGINAL, 0)
    if frozen is not None:
        return frozen.locales  # type: ignore[no-any-return]
    contact = contact if contact is not None else getattr(document, "contact", None)
    return document_locales(contact, document.organisation)


class RegenerateError(ValueError):
    pass


def regenerate(
    kind: str, document: Any, language: str, *, revision: int = 0, user: Any = None
) -> IssuedDocument:
    """A new rendition of an issued document in ``language`` (en-ca, fr-ca or bilingual)."""
    with _scope(document.organisation):
        return _regenerate(kind, document, language, revision=revision, user=user)


def _regenerate(
    kind: str, document: Any, language: str, *, revision: int, user: Any
) -> IssuedDocument:
    language = (language or "").strip().lower().replace("_", "-")
    if language not in (*ISSUED_LANGUAGES, BILINGUAL):
        raise RegenerateError("unsupported language")
    original = rendition(kind, document.public_id, ORIGINAL, revision)
    if original is None:
        raise RegenerateError("not issued")
    if language == BILINGUAL:
        primary = original.language
        secondary = next(code for code in ISSUED_LANGUAGES if code != primary)
    else:
        primary, secondary = language, ""
    with transaction.atomic():
        top = IssuedDocument.objects.select_for_update().filter(
            kind=kind, document_id=document.public_id, revision=revision
        )
        latest = top.aggregate(n=Max("rendition"))["n"] or ORIGINAL
        row = IssuedDocument(
            organisation=document.organisation,
            kind=kind,
            document_id=document.public_id,
            revision=revision,
            rendition=latest + 1,
            language=primary,
            secondary_language=secondary,
            source=IssuedSource.REGENERATED,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        row.save()
    return row


def as_json(row: IssuedDocument) -> dict[str, Any]:
    return {
        "rendition": row.rendition,
        "revision": row.revision,
        "language": row.language,
        "secondary_language": row.secondary_language,
        "bilingual": bool(row.secondary_language),
        "source": row.source,
        "original": row.rendition == ORIGINAL,
        "created_at": row.created_at,
    }


# ---- renderers per kind ----------------------------------------------------------------------


@dataclass(frozen=True)
class Renderer:
    """How to find a document of a kind and print it in a locale."""

    side: str  # "sales" or "purchases" (permission of the endpoint)
    load: Callable[[Any], Any]
    render: Callable[[Any, int, DocumentLocales], bytes]
    file_name: Callable[[Any, int], str]


def _invoice(public_id: Any) -> Any:
    from numo9.sales.models import Invoice

    return Invoice.objects.filter(public_id=public_id, deleted_at__isnull=True).first()


def _render_invoice(invoice: Any, revision: int, locales: DocumentLocales) -> bytes:
    from numo9.sales.models import InvoiceRevision
    from numo9.sales.pdf import render_invoice_pdf, render_revision_pdf

    found = InvoiceRevision.objects.filter(invoice=invoice, revision=revision).first()
    if found is not None and found.pk != invoice.current_revision_id:
        return render_revision_pdf(found, locales=locales)
    return render_invoice_pdf(invoice, locales=locales)


def _credit_note(public_id: Any) -> Any:
    from numo9.sales.models import CreditNote

    return CreditNote.objects.filter(public_id=public_id, deleted_at__isnull=True).first()


def _render_credit_note(note: Any, revision: int, locales: DocumentLocales) -> bytes:
    from numo9.sales.pdf import render_credit_note_pdf

    return render_credit_note_pdf(note, locales=locales)


def _quote(public_id: Any) -> Any:
    from numo9.sales.models import Quote

    return Quote.objects.filter(public_id=public_id, deleted_at__isnull=True).first()


def _render_quote(quote: Any, revision: int, locales: DocumentLocales) -> bytes:
    from numo9.sales.pdf import render_quote_pdf

    return render_quote_pdf(quote, locales=locales)


def _purchase_order(public_id: Any) -> Any:
    from numo9.purchases.models import PurchaseOrder

    return PurchaseOrder.objects.filter(public_id=public_id, deleted_at__isnull=True).first()


def _render_purchase_order(order: Any, revision: int, locales: DocumentLocales) -> bytes:
    from numo9.purchases.pdf import render_purchase_order_pdf

    return render_purchase_order_pdf(order, locales=locales)


def _statement(public_id: Any) -> Any:
    from numo9.contacts.models import StatementSend

    return StatementSend.objects.filter(public_id=public_id).first()


def _render_statement(sent: Any, revision: int, locales: DocumentLocales) -> bytes:
    """The statement as sent (same kind and dates), rebuilt from the ledger in ``locales``."""
    from numo9.contacts.statement_engine import build_statement
    from numo9.contacts.statements import render_statement_pdf

    document = build_statement(
        sent.contact, sent.kind, sent.as_at, start=sent.period_start, issue_date=sent.as_at
    )
    return render_statement_pdf(document, locale=locales.primary)


def _name(prefix: str) -> Callable[[Any, int], str]:
    def name(document: Any, revision: int) -> str:
        number = getattr(document, "number", "") or str(document.public_id)[:8]
        return f"{prefix}-{number}{f'-{revision}' if revision else ''}"

    return name


RENDERERS: dict[str, Renderer] = {
    IssuedKind.INVOICE: Renderer("sales", _invoice, _render_invoice, _name("invoice")),
    IssuedKind.CREDIT_NOTE: Renderer(
        "sales", _credit_note, _render_credit_note, _name("credit-note")
    ),
    IssuedKind.QUOTE: Renderer("sales", _quote, _render_quote, _name("quote")),
    IssuedKind.PURCHASE_ORDER: Renderer(
        "purchases", _purchase_order, _render_purchase_order, _name("purchase-order")
    ),
    IssuedKind.STATEMENT: Renderer("sales", _statement, _render_statement, _name("statement")),
}

"""Issued document languages and renditions (X-02-T24), under ``/api/v1/o/<org>/``:

- ``GET documents/<side>/<kind>/<id>/renditions[?revision=n]`` — the issue language (rendition
  1) and every "Regenerate in other language" copy;
- ``POST documents/<side>/<kind>/<id>/regenerate`` ``{language: en-ca|fr-ca|bilingual,
  revision?}`` — a new rendition (201); the original is kept; 400 when the document was never
  issued (a draft follows its contact) or the language is not supported;
- ``GET documents/<side>/<kind>/<id>/renditions/<n>/pdf[?revision=n]`` — that rendition's PDF;
- ``GET documents/<side>/<kind>/<id>/language`` — the LanguageChip (X-02-T25): ``{effective:
  {primary, secondary, source}, issued, chosen}``; ``POST`` ``{language: en-ca|fr-ca|bilingual|""}``
  sets "Change for this document" on a draft (409 ``documents.language.issued`` once issued:
  use regenerate).

``<side>`` is ``sales`` (``invoice``, ``quote``, ``credit_note``, ``statement`` — the id of a
``StatementSend``) or ``purchases`` (``purchase_order``). Permissions
``sales|purchases.document.view`` to read, ``…document.regenerate`` to regenerate; audited
(``IssuedDocument`` is an audited model).
"""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.rbac.drf import requires_permission

from . import issued
from .models import IssuedDocument
from .permissions import (
    PURCHASE_DOCUMENTS_REGENERATE,
    PURCHASE_DOCUMENTS_VIEW,
    SALES_DOCUMENTS_REGENERATE,
    SALES_DOCUMENTS_VIEW,
)


class ChooseSerializer(serializers.Serializer[Any]):
    language = serializers.ChoiceField(
        choices=("", "en-ca", "fr-ca", "bilingual"), allow_blank=True
    )


class RegenerateSerializer(serializers.Serializer[Any]):
    language = serializers.ChoiceField(choices=("en-ca", "fr-ca", "bilingual"))
    revision = serializers.IntegerField(min_value=0, required=False, default=0)


def _revision(request: Request) -> int:
    raw = request.query_params.get("revision", "0")
    if not raw.isdigit():
        raise ValidationError({"revision": [_("Use a whole number.")]})
    return int(raw)


class _Issued(APIView):
    queryset = IssuedDocument._base_manager.none()  # tenant sweep: rows of IssuedDocument
    side = "sales"

    def _document(self, kind: str, public_id: Any) -> tuple[issued.Renderer, Any]:
        renderer = issued.RENDERERS.get(kind)
        if renderer is None or renderer.side != self.side:
            raise NotFound(_("There's no such document."))
        document = renderer.load(public_id)
        if document is None:
            raise NotFound(_("There's no such document."))
        return renderer, document

    def _list(self, request: Request, kind: str, public_id: Any) -> Response:
        self._document(kind, public_id)
        wanted = request.query_params.get("revision")
        rows = issued.renditions(kind, public_id, _revision(request) if wanted else None)
        return Response({"results": [issued.as_json(r) for r in rows]})

    def _state(self, kind: str, public_id: Any) -> Response:
        renderer, document = self._document(kind, public_id)
        state = issued.language_state(kind, document, issued=renderer.is_issued(document))
        return Response(state)

    def _choose(self, request: Request, kind: str, public_id: Any) -> Response:
        renderer, document = self._document(kind, public_id)
        body = ChooseSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if renderer.is_issued(document):
            return Response(
                {
                    "code": "documents.language.issued",
                    "detail": _(
                        "This document has been issued: its language is kept. Regenerate it "
                        "in the other language instead."
                    ),
                },
                status=status.HTTP_409_CONFLICT,
            )
        try:
            issued.choose_for_document(
                kind, document, body.validated_data["language"], user=request.user
            )
        except issued.RegenerateError:
            return Response(
                {
                    "code": "documents.language.issued",
                    "detail": _(
                        "This document has been issued: its language is kept. Regenerate it "
                        "in the other language instead."
                    ),
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(issued.language_state(kind, document, issued=False))

    def _regenerate(self, request: Request, kind: str, public_id: Any) -> Response:
        renderer, document = self._document(kind, public_id)
        body = RegenerateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if not renderer.is_issued(document):
            return Response(
                {
                    "code": "documents.rendition.not_issued",
                    "detail": _(
                        "This document hasn't been issued yet: it prints in its contact's language."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            row = issued.regenerate(
                kind,
                document,
                body.validated_data["language"],
                revision=body.validated_data["revision"],
                user=request.user,
            )
        except issued.RegenerateError:
            return Response(
                {
                    "code": "documents.rendition.not_issued",
                    "detail": _(
                        "This document hasn't been issued yet: it prints in its contact's language."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(issued.as_json(row), status=status.HTTP_201_CREATED)

    def _pdf(self, request: Request, kind: str, public_id: Any, number: int) -> HttpResponse:
        renderer, document = self._document(kind, public_id)
        revision = _revision(request)
        row = issued.rendition(kind, public_id, number, revision)
        if row is None:
            raise NotFound(_("There's no such rendition of this document."))
        data = renderer.render(document, revision, row.locales)
        name = f"{renderer.file_name(document, revision)}-{row.language}.pdf"
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{name}"'
        response["Content-Language"] = row.language
        return response


_LIST = extend_schema(
    parameters=[OpenApiParameter("revision", int, required=False)],
    responses={200: OpenApiTypes.OBJECT},
)
_REGENERATE = extend_schema(request=RegenerateSerializer, responses={201: OpenApiTypes.OBJECT})
_PDF = extend_schema(
    parameters=[OpenApiParameter("revision", int, required=False)],
    responses={(200, "application/pdf"): bytes},
)


_STATE = extend_schema(responses={200: OpenApiTypes.OBJECT})
_CHOOSE = extend_schema(request=ChooseSerializer, responses={200: OpenApiTypes.OBJECT})


class SalesLanguageView(_Issued):
    @requires_permission(SALES_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_sales_language")
    @_STATE
    def get(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._state(kind, public_id)

    @requires_permission(SALES_DOCUMENTS_REGENERATE.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_sales_language_set")
    @_CHOOSE
    def post(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._choose(request, kind, public_id)


class PurchaseLanguageView(_Issued):
    side = "purchases"

    @requires_permission(PURCHASE_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_purchases_language")
    @_STATE
    def get(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._state(kind, public_id)

    @requires_permission(PURCHASE_DOCUMENTS_REGENERATE.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_purchases_language_set")
    @_CHOOSE
    def post(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._choose(request, kind, public_id)


class SalesRenditionsView(_Issued):
    @requires_permission(SALES_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_sales_renditions")
    @_LIST
    def get(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._list(request, kind, public_id)


class SalesRegenerateView(_Issued):
    @requires_permission(SALES_DOCUMENTS_REGENERATE.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_sales_regenerate")
    @_REGENERATE
    def post(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._regenerate(request, kind, public_id)


class SalesRenditionPdfView(_Issued):
    @requires_permission(SALES_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_sales_rendition_pdf")
    @_PDF
    def get(self, request: Request, org: Any, kind: str, public_id: Any, n: int) -> HttpResponse:
        return self._pdf(request, kind, public_id, n)


class PurchaseRenditionsView(_Issued):
    side = "purchases"

    @requires_permission(PURCHASE_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_purchases_renditions")
    @_LIST
    def get(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._list(request, kind, public_id)


class PurchaseRegenerateView(_Issued):
    side = "purchases"

    @requires_permission(PURCHASE_DOCUMENTS_REGENERATE.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_purchases_regenerate")
    @_REGENERATE
    def post(self, request: Request, org: Any, kind: str, public_id: Any) -> Response:
        return self._regenerate(request, kind, public_id)


class PurchaseRenditionPdfView(_Issued):
    side = "purchases"

    @requires_permission(PURCHASE_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(operation_id="documents_purchases_rendition_pdf")
    @_PDF
    def get(self, request: Request, org: Any, kind: str, public_id: Any, n: int) -> HttpResponse:
        return self._pdf(request, kind, public_id, n)


class TemplatePreviewView(APIView):
    """X-02-T45: ``GET documents/templates/preview?kind=invoice|statement&sample=toronto|montreal``
    — the template filled with Canadian sample data, as a PDF, for the editor's EN/FR frames."""

    queryset = IssuedDocument._base_manager.none()

    @requires_permission(SALES_DOCUMENTS_VIEW.key)
    @requires_feature(CORE)
    @extend_schema(
        operation_id="documents_template_preview",
        parameters=[
            OpenApiParameter("kind", str, enum=["invoice", "statement"]),
            OpenApiParameter("sample", str, enum=["toronto", "montreal"]),
        ],
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> HttpResponse:
        from numo9.tenancy.context import current_org

        from .template_preview import KINDS, SAMPLES, render_sample

        kind = request.query_params.get("kind", "invoice")
        sample = request.query_params.get("sample", "toronto")
        if kind not in KINDS or sample not in SAMPLES:
            raise NotFound(_("There's no such sample document."))
        data = render_sample(kind, sample, current_org())
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="sample-{kind}-{sample}.pdf"'
        response["Content-Language"] = SAMPLES[sample]
        return response

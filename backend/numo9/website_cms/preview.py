"""Preview of unpublished pages (Q-03-T08): signed token → Next.js draft mode.

The editor's **Preview** link opens the website's ``/api/cms/preview?token=…`` route. The token is
signed by Django (``django.core.signing``, salt ``numo9.cms.preview``), names one page language and
is valid for ``PREVIEW_SECONDS`` (1 hour). The website checks it by calling
``GET /api/public/v1/cms/preview/?token=`` — which answers the page built from its **latest**
revision (draft included) with ``preview: true``, never cached (``Cache-Control: no-store``,
``X-Robots-Tag: noindex``) — then turns on Next.js draft mode with the token in an http-only
cookie and opens the page. Without a valid token the website only ever reads the published
content API: the public never sees a draft. An expired or forged token answers 404
``cms.preview.expired``.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.i18n.errors import api_error
from numo9.rbac.drf import PUBLIC, requires_permission

from . import errors
from .models import PageLocale
from .public import PageSerializer, page_body

SALT = "numo9.cms.preview"
PREVIEW_SECONDS = 3600


def make_token(page_locale: PageLocale) -> str:
    return signing.dumps({"pl": str(page_locale.public_id)}, salt=SALT, compress=True)


def read_token(token: str) -> PageLocale | None:
    try:
        data: Any = signing.loads(token, salt=SALT, max_age=PREVIEW_SECONDS)
    except signing.BadSignature:  # includes SignatureExpired
        return None
    if not isinstance(data, dict) or not isinstance(data.get("pl"), str):
        return None
    return (
        PageLocale.objects.filter(public_id=data["pl"], latest_revision__isnull=False)
        .select_related("page", "latest_revision")
        .first()
    )


def preview_url(page_locale: PageLocale) -> str:
    """The website route that checks the token and opens the page in draft mode."""
    base = settings.NUMO9_WEBSITE_URL.rstrip("/")
    return f"{base}/api/cms/preview?{urlencode({'token': make_token(page_locale)})}"


class PreviewPageView(APIView):
    authentication_classes: list[type] = []  # the signed token is the credential

    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_preview",
        summary="Website preview: a page's latest (unpublished) revision for a signed token",
        parameters=[OpenApiParameter("token", OpenApiTypes.STR, required=True)],
        responses=PageSerializer,
        auth=[],
    )
    def get(self, request: Request) -> Response:
        page_locale = read_token(request.query_params.get("token", ""))
        if page_locale is None:
            raise api_error(errors.PREVIEW_EXPIRED)
        body = page_body(page_locale, page_locale.latest_revision)
        body["preview"] = True
        body["status"] = page_locale.status
        response = Response(body)
        response["Cache-Control"] = "no-store"
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response

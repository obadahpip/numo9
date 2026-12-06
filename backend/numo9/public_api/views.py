"""Base view of the public API (W-01-T03, ADR-0019).

Every ``/api/public/v1`` endpoint subclasses ``PublicAPIView``. It replaces the internal API's
defaults with the public ones, per view (DRF settings are global, these are not):

- JSON only (``renderer_classes`` / ``parser_classes``; multipart where a view adds it);
- **problem+json** errors for everything that goes wrong (``errors.exception_handler``), an
  unexpected exception included (logged, answered 500 with the request id);
- no session authentication and no CSRF: credentials are API keys and OAuth tokens (T05, T06);
- no URL versioning class: the major version is the URL prefix, the response headers say which
  (T34);
- the hooks the later tasks fill: authentication + tenant context (T05/T06), scopes (T07), rate
  limits (T09), idempotency (T10), request log (T27).

Unknown paths under the prefix answer the problem+json 404 (``NotFoundView``, last route).
"""

from __future__ import annotations

import logging
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import PUBLIC, RequiresPermission

from . import errors

logger = logging.getLogger("numo9.public_api")

API_VERSION = "1"


class PublicAPIView(APIView):
    renderer_classes = [JSONRenderer]
    parser_classes = [JSONParser]
    authentication_classes: list[type] = []
    permission_classes: list[type] = [RequiresPermission]
    throttle_classes: list[type] = []
    versioning_class = None

    def get_exception_handler(self) -> Any:
        return errors.exception_handler

    def handle_exception(self, exc: Exception) -> Response:
        try:
            return super().handle_exception(exc)
        except Exception:
            logger.exception("public_api.unhandled", extra={"path": self.request.path})
            return errors.server_error(self.request)


class ApiRootView(PublicAPIView):
    """``GET /api/public/v1/`` — what this API is and where its documents are (no credential)."""

    required_permission = PUBLIC
    required_feature = CORE

    @extend_schema(operation_id="public_root", summary="API version and links", auth=[])
    def get(self, request: Request) -> Response:
        return Response(
            {
                "api_version": API_VERSION,
                "documentation": "/developers",
                "openapi": "/api/public/v1/openapi.json",
            }
        )


class NotFoundView(PublicAPIView):
    """Any other path under the prefix: the problem+json 404 for every method."""

    required_permission = PUBLIC
    required_feature = CORE

    def _missing(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return errors.problem_response(404, errors.NOT_FOUND.code, errors.NOT_FOUND.text(), request)

    get = post = put = patch = delete = _missing

"""Base view of the public API (W-01-T03, ADR-0019).

Every ``/api/public/v1`` endpoint subclasses ``PublicAPIView``. It replaces the internal API's
defaults with the public ones, per view (DRF settings are global, these are not):

- JSON only (``renderer_classes`` / ``parser_classes``; multipart where a view adds it);
- **problem+json** errors for everything that goes wrong (``errors.exception_handler``), an
  unexpected exception included (logged, answered 500 with the request id);
- no session authentication and no CSRF: credentials are API keys (T05) and OAuth tokens (T06),
  resolved to a ``Principal`` whose organisation becomes the tenant context of the **whole**
  request (managers, row-level security, audit) — the organisation is never taken from the URL;
- every audit event written during the call carries ``meta.api_client`` (kind, id, name);
- no URL versioning class: the major version is the URL prefix, the response headers say which
  (T34);
- the hooks the later tasks fill: authentication + tenant context (T05/T06), scopes (T07), rate
  limits (T09), idempotency (T10), request log (T27).

Unknown paths under the prefix answer the problem+json 404 (``NotFoundView``, last route).
"""

from __future__ import annotations

import logging
import time
from contextlib import ExitStack
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotAuthenticated
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, RequiresFeature
from numo9.rbac.drf import AUTHENTICATED, PUBLIC
from numo9.tenancy.context import org_context

from . import errors, idempotency, ratelimit
from .auth import ApiKeyAuthentication, Principal
from .models import IdempotencyRecord
from .oauth import OAuthTokenAuthentication
from .permissions_drf import PublicApiPermission, principal_of

logger = logging.getLogger("numo9.public_api")

API_VERSION = "1"


class PublicAPIView(APIView):
    renderer_classes = [JSONRenderer]
    parser_classes = [JSONParser]
    authentication_classes: list[type] = [ApiKeyAuthentication, OAuthTokenAuthentication]
    # Credential, scope, product, read-only, delegated permission — then the feature key.
    permission_classes: list[type] = [PublicApiPermission, RequiresFeature]
    throttle_classes: list[type] = []
    versioning_class = None
    _idempotency: IdempotencyRecord | None = None
    _ratelimit_headers: dict[str, str] | None = None

    @property
    def principal(self) -> Principal | None:
        return principal_of(self.request)

    def require_principal(self) -> Principal:
        """The caller's credential (every non-PUBLIC view has one: the permission class)."""
        principal = principal_of(self.request)
        if principal is None:
            raise NotAuthenticated
        return principal

    def dispatch(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        self._started = time.monotonic()
        self._tenant = ExitStack()
        try:
            return super().dispatch(request, *args, **kwargs)
        finally:
            self._tenant.close()

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        self.format_kwarg = self.get_format_suffix(**kwargs)
        neg = self.perform_content_negotiation(request)
        request.accepted_renderer, request.accepted_media_type = neg
        request.version, request.versioning_scheme = None, None
        if not getattr(self, "survives_sunset", False):
            from .versioning import sunset_passed

            retired = sunset_passed()
            if retired is not None:  # T34: after the sunset date v1 answers 410 Gone
                raise errors.catalogue_error(
                    errors.API_VERSION_SUNSET,
                    version=API_VERSION,
                    sunset=retired.sunset.date().isoformat(),
                )
        self.perform_authentication(request)
        principal = principal_of(request)
        if principal is not None:
            self._tenant.enter_context(org_context(principal.organisation))
            # Audit (A-04-T04): events written in this request name the credential.
            request._request.api_client = principal.audit_meta()  # type: ignore[attr-defined]
        if principal is not None:
            self.apply_rate_limit(principal)
        self.check_permissions(request)
        self.check_throttles(request)
        key = request.headers.get(idempotency.HEADER)
        if key is not None and request.method == "POST" and principal is not None:
            self._idempotency = idempotency.begin(
                principal, key, request.method, request.path, request.data
            )

    def apply_rate_limit(self, principal: Principal) -> None:
        """Per-credential and per-organisation buckets (T09); 429 when either is empty."""
        if not ratelimit.enabled():
            return
        outcome = ratelimit.take(principal)
        if outcome is None:
            return
        self._ratelimit_headers = outcome.headers()
        if not outcome.allowed:
            raise errors.catalogue_error(errors.RATE_LIMITED, seconds=outcome.retry_after)

    def finalize_response(
        self, request: Request, response: Response, *args: Any, **kwargs: Any
    ) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)
        from .versioning import headers as version_headers

        for name, value in version_headers(base_url=request.build_absolute_uri("/")[:-1]).items():
            response[name] = value  # T34: Numo9-Api-Version (+ Deprecation / Sunset / Link)
        record = self._idempotency
        if record is not None:
            self._idempotency = None
            idempotency.finish(record, response)
        for name, value in (self._ratelimit_headers or {}).items():
            response[name] = value
        if response.status_code == 429 and isinstance(getattr(response, "data", None), dict):
            retry = (self._ratelimit_headers or {}).get("Retry-After")
            if retry:
                response.data.setdefault("retry_after", int(retry))
        principal = principal_of(request)
        if principal is not None:  # T27: one request-log row per authenticated call
            from . import requestlog

            requestlog.record(
                principal, request, response, getattr(self, "_started", time.monotonic())
            )
        return response

    def get_exception_handler(self) -> Any:
        return errors.exception_handler

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, idempotency.Replay):
            return exc.response
        try:
            return super().handle_exception(exc)
        except Exception:
            logger.exception("public_api.unhandled", extra={"path": self.request.path})
            return errors.server_error(self.request)


class ApiRootView(PublicAPIView):
    """``GET /api/public/v1/`` — what this API is and where its documents are (no credential)."""

    survives_sunset = True
    required_permission = PUBLIC
    required_feature = CORE

    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        return Response(
            {
                "api_version": API_VERSION,
                "documentation": "/developers",
                "openapi": "/api/public/v1/openapi.json",
            }
        )


class OpenApiView(PublicAPIView):
    """``GET /api/public/v1/openapi.json`` — the OpenAPI 3.1 document of this API."""

    survives_sunset = True
    required_permission = PUBLIC
    required_feature = CORE
    _cached: dict[str, Any] | None = None

    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        from .openapi import public_schema

        if OpenApiView._cached is None:
            OpenApiView._cached = public_schema()
        return Response(OpenApiView._cached)


class _OrgRef(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()


class CredentialSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=[("api_key", "api_key"), ("oauth", "oauth")])
    id = serializers.UUIDField()
    name = serializers.CharField()
    scopes = serializers.ListField(child=serializers.CharField())
    mode = serializers.ChoiceField(choices=[("live", "live"), ("test", "test")])
    organisation = _OrgRef()


class CredentialView(PublicAPIView):
    """``GET /api/public/v1/credential`` — the credential making the call: kind, name, scopes,
    mode and organisation (a first call to check a key works)."""

    required_permission = AUTHENTICATED
    required_feature = CORE

    @extend_schema(
        operation_id="credential_get",
        summary="The credential making this call",
        responses={200: CredentialSerializer},
        tags=["Credential"],
    )
    def get(self, request: Request) -> Response:
        principal = self.require_principal()
        organisation = principal.organisation
        return Response(
            {
                "kind": principal.kind,
                "id": principal.id,
                "name": principal.name,
                "scopes": sorted(principal.scopes),
                "mode": principal.mode,
                "organisation": {"id": str(organisation.public_id), "name": organisation.name},
            }
        )


class NotFoundView(PublicAPIView):
    """Any other path under the prefix: the problem+json 404 for every method."""

    required_permission = PUBLIC
    required_feature = CORE

    @extend_schema(exclude=True)
    def _missing(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return errors.problem_response(404, errors.NOT_FOUND.code, errors.NOT_FOUND.text(), request)

    get = post = put = patch = delete = _missing

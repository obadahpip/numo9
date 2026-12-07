"""URLconf for the public-API skeleton tests (W-01-T03): the real public routes plus views that
raise the errors every public endpoint can answer (400, 402, 429, 500)."""

from typing import Any

from django.urls import include, path
from rest_framework import serializers
from rest_framework.exceptions import Throttled
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import CORE
from numo9.public_api import errors
from numo9.public_api.views import PublicAPIView
from numo9.rbac.drf import PUBLIC


class _Body(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=5)
    lines = serializers.ListField(child=serializers.DecimalField(max_digits=6, decimal_places=2))


class RaisingView(PublicAPIView):
    required_permission = PUBLIC
    required_feature = CORE

    def get(self, request: Request, kind: str) -> Response:
        if kind == "402":
            raise errors.catalogue_error(errors.PRODUCT_NOT_IN_PACKAGE, product="Payroll")
        if kind == "429":
            raise Throttled(wait=7)
        if kind == "500":
            raise RuntimeError("boom")
        return Response({"ok": True})

    def post(self, request: Request, kind: str) -> Response:
        incoming = _Body(data=request.data)
        incoming.is_valid(raise_exception=True)
        return Response(incoming.validated_data)


urlpatterns = [
    path("api/public/v1/_test/<str:kind>", RaisingView.as_view()),
    path("api/public/v1/", include("numo9.public_api.urls")),
]

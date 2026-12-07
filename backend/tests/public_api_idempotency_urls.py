"""URLconf for the idempotency tests (W-01-T10): a POST that creates a widget, one that fails
with a 400, and one that crashes (500)."""

from typing import Any

from django.urls import include, path
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.public_api.drf import requires_scope
from numo9.public_api.views import PublicAPIView
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org
from tests.testapp.models import Widget


class _In(serializers.Serializer[Any]):
    label = serializers.CharField(max_length=50)  # type: ignore[assignment]


class WidgetCreate(PublicAPIView):
    queryset = Widget._base_manager.none()
    calls = 0

    @requires_permission("contacts.contacts.manage")
    @requires_feature("accounting.contacts.write")
    @requires_scope("accounting:write")
    def post(self, request: Request) -> Response:
        incoming = _In(data=request.data)
        incoming.is_valid(raise_exception=True)
        if incoming.validated_data["label"] == "crash":
            raise RuntimeError("boom")
        row = Widget.objects.create(organisation=current_org(), **incoming.validated_data)
        response = Response({"id": str(row.public_id), "label": row.label}, status=201)
        response["Location"] = f"/api/public/v1/widgets/{row.public_id}"
        return response


urlpatterns = [
    path("api/public/v1/widgets", WidgetCreate.as_view()),
    path("api/public/v1/", include("numo9.public_api.urls")),
]

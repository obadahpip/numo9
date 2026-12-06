"""URLconf for the scope tests (W-01-T07): the real public routes plus a payroll read view and
an accounting write view declared like every public resource view."""

from typing import Any

from django.urls import include, path
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.public_api.drf import requires_scope
from numo9.public_api.views import PublicAPIView
from numo9.rbac.drf import requires_permission


class PayrollProbe(PublicAPIView):
    @requires_permission("payroll.runs.view")
    @requires_feature("payroll.core.read")
    @requires_scope("payroll:read")
    def get(self, request: Request) -> Response:
        return Response({"ok": True})


class AccountingProbe(PublicAPIView):
    required_scope = {"GET": "accounting:read", "POST": "accounting:write"}

    @requires_permission("contacts.contacts.view")
    @requires_feature("accounting.contacts.read")
    def get(self, request: Request) -> Response:
        return Response({"ok": True})

    @requires_permission("contacts.contacts.manage")
    @requires_feature("accounting.contacts.write")
    def post(self, request: Request) -> Response:
        return Response({"ok": True}, status=201)


class InventoryProbe(PublicAPIView):
    required_scope = {"GET": "inventory:read", "POST": "inventory:write"}

    @requires_permission("contacts.contacts.view")
    @requires_feature("inventory.items.read")
    def get(self, request: Request) -> Response:
        return Response({"ok": True})

    @requires_permission("contacts.contacts.view")
    @requires_feature("inventory.items.write")
    def post(self, request: Request) -> Response:
        return Response({"ok": True}, status=201)


class Undeclared(PublicAPIView):
    @requires_permission("contacts.contacts.view")
    @requires_feature("accounting.contacts.read")
    def get(self, request: Request, **kwargs: Any) -> Response:
        return Response({"ok": True})


urlpatterns = [
    path("api/public/v1/_probe/payroll", PayrollProbe.as_view()),
    path("api/public/v1/_probe/accounting", AccountingProbe.as_view()),
    path("api/public/v1/_probe/inventory", InventoryProbe.as_view()),
    path("api/public/v1/_probe/undeclared", Undeclared.as_view()),
    path("api/public/v1/", include("numo9.public_api.urls")),
]

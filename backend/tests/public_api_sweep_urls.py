"""URLconfs for the public sweep tests (W-01-T08): widget views written correctly (the
organisation-scoped manager) and leaky ones (the base manager), declared like real resources."""

from typing import Any

from django.urls import path
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.public_api.drf import requires_scope
from numo9.public_api.views import PublicAPIView
from numo9.rbac.drf import requires_permission
from tests.testapp.models import Widget


def _widget(row: Widget) -> dict[str, str]:
    return {"id": str(row.public_id), "label": row.label}


class _Base(PublicAPIView):
    queryset = Widget._base_manager.none()
    leaky = False

    def rows(self) -> Any:
        return Widget._base_manager.all() if self.leaky else Widget.objects.all()


class WidgetList(_Base):
    @requires_permission("contacts.contacts.view")
    @requires_feature("accounting.contacts.read")
    @requires_scope("accounting:read")
    def get(self, request: Request) -> Response:
        return Response({"data": [_widget(w) for w in self.rows()]})


class WidgetDetail(_Base):
    @requires_permission("contacts.contacts.view")
    @requires_feature("accounting.contacts.read")
    @requires_scope("accounting:read")
    def get(self, request: Request, public_id: Any) -> Response:
        row = self.rows().filter(public_id=public_id).first()
        if row is None:
            raise NotFound
        return Response(_widget(row))


class LeakyList(WidgetList):
    leaky = True


class LeakyDetail(WidgetDetail):
    leaky = True


clean = [
    path("api/public/v1/widgets", WidgetList.as_view()),
    path("api/public/v1/widgets/<uuid:public_id>", WidgetDetail.as_view()),
]
leaky_list = [path("api/public/v1/widgets", LeakyList.as_view())]
leaky_detail = [path("api/public/v1/widgets/<uuid:public_id>", LeakyDetail.as_view())]
urlpatterns = clean

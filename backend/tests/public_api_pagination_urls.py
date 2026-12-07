"""URLconf for the pagination tests (W-01-T11): a widget list with the shared conventions."""

from django.db.models import Q
from django.urls import path
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.public_api.drf import requires_scope
from numo9.public_api.pagination import Filters, paginate
from numo9.public_api.views import PublicAPIView
from numo9.rbac.drf import requires_permission
from tests.testapp.models import Widget

FILTERS = Filters(statuses={"blue": Q(label__startswith="blue"), "red": Q(label__startswith="red")})


class WidgetList(PublicAPIView):
    queryset = Widget._base_manager.none()

    @requires_permission("contacts.contacts.view")
    @requires_feature("accounting.contacts.read")
    @requires_scope("accounting:read")
    def get(self, request: Request) -> Response:
        return paginate(
            request,
            Widget.objects.all(),
            lambda w: {"id": str(w.public_id), "label": w.label},
            FILTERS,
        )


urlpatterns = [path("api/public/v1/widgets", WidgetList.as_view())]

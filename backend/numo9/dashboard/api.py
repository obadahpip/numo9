"""Organisation dashboard API (K-05-T06), under ``/api/v1/o/<org>/``.

- ``GET dashboard`` — the person's layout (``layout_for``: their role's default the first time):
  ``{"role", "customised", "widgets": [{"key", "settings", "name", "description", "state",
  "product", "product_name"}], "library": [...every widget, with "on_dashboard"], "as_of"}``.
  ``state`` is ``available``, ``gated`` (the organisation's package lacks the widget's feature)
  or ``forbidden`` (the person lacks its permission) — a widget is listed either way, so the
  screen shows its explanation in place;
- ``PUT dashboard`` ``{"widgets": [{"key", "settings"}, …]}`` — save the order and settings
  (400 ``dashboard.<unknown_widget|duplicate_widget|bad_setting|bad_layout>`` naming the widget
  and the setting); ``POST dashboard/reset`` — back to the role default;
- ``GET dashboard/widgets/<key>`` — one widget's figures (``dashboard.data``,
  ``dashboard.attention``, ``dashboard.deadlines``) with the person's settings for it (query
  parameters override them: ``?months=12``, ``?period=ytd``). A **gated** widget answers
  **402 with the gate** — ``{"code": "dashboard.widget.gated", "gated": true, "widget",
  "feature", "product", "product_name", "packages"}`` — information for the widget's gated
  state, not an error of the page; a widget the person may not see answers 403
  (``dashboard.widget.forbidden``, the permission named); an unknown key 404.

Every endpoint needs ``organisation.profile.view`` (every role) and is part of every package
(the widgets gate themselves). One endpoint per widget keeps them independent: one slow or
failing widget never holds up another (K-05 risk: N+1 across widgets).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, packages_with, product_of
from numo9.catalogue.entitlements import get_resolver
from numo9.catalogue.texts import product_name
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from .layouts import LayoutError, layout_for, reset_layout, save_layout, visible_widgets
from .widgets import LIBRARY, WidgetType

VIEW = "organisation.profile.view"


def _org() -> Any:
    organisation = current_org()
    if organisation is None:  # RequiresPermission answered 404 already
        raise NotFound()
    return organisation


#: The permission each widget's figures need (none: everyone who opens the home).
PERMISSIONS: dict[str, str] = {
    "bank_cash": "accounting.banking.view",
    "cash_in_out": "accounting.banking.view",
    "invoices_owed": "reports.reports.view",
    "bills_to_pay": "reports.reports.view",
    "pnl_snapshot": "reports.reports.view",
    "account_watchlist": "reports.reports.view",
    "deadlines": "tax.returns.view",
    "exceptions": "accounting.assurance.view",
}


#: Financial widgets also need the permission of the books they summarise: a role that only
#: reads reports for its own module (payroll specialist) never sees income, expenses, receivables
#: or payables on the home page.
ALSO_NEEDED: dict[str, str] = {
    "invoices_owed": "sales.invoices.view",
    "bills_to_pay": "purchases.bills.view",
    "pnl_snapshot": "accounting.journals.view",
    "account_watchlist": "accounting.journals.view",
}


def widget_state(widget: WidgetType, user: Any, organisation: Any) -> str:
    if widget.feature != CORE and not get_resolver().allows(organisation, widget.feature):
        return "gated"
    for needed in (PERMISSIONS.get(widget.key), ALSO_NEEDED.get(widget.key)):
        if needed and not has_perm(user, organisation, needed):
            return "forbidden"
    return "available"


def _describe(widget: WidgetType, user: Any, organisation: Any) -> dict[str, Any]:
    product = "" if widget.feature == CORE else product_of(widget.feature)
    return {
        "key": widget.key,
        "name": str(widget.name),
        "description": str(widget.description),
        "feature": widget.feature,
        "product": product,
        "product_name": product_name(product) if product else "",
        "state": widget_state(widget, user, organisation),
        "settings_schema": {
            name: {"default": default} for name, (default, _check) in widget.settings.items()
        },
    }


def layout_body(user: Any, organisation: Any) -> dict[str, Any]:
    from numo9.contacts.models import organisation_today

    layout = layout_for(user, organisation)
    widgets = visible_widgets(layout)
    shown = {item["key"] for item in widgets}
    return {
        "role": layout.role,
        "customised": layout.customised,
        # Only what the person may see: a widget their role doesn't include is not rendered at
        # all (and not offered in the library); a gated one stays, with its upgrade explanation.
        "widgets": [
            described
            for described in (
                {
                    **_describe(LIBRARY[item["key"]], user, organisation),
                    "settings": item["settings"],
                }
                for item in widgets
            )
            if described["state"] != "forbidden"
        ],
        "library": [
            described
            for described in (
                {**_describe(widget, user, organisation), "on_dashboard": widget.key in shown}
                for widget in LIBRARY.values()
            )
            if described["state"] != "forbidden"
        ],
        "as_of": organisation_today(organisation).isoformat(),
    }


def _refused(error: LayoutError) -> Response:
    return Response(
        {
            "code": f"dashboard.{error.code}",
            "detail": _("The dashboard layout wasn't saved: %(problem)s.")
            % {"problem": error.code.replace("_", " ")},
            "widget": error.key,
            "setting": error.setting,
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


class DashboardView(APIView):
    required_feature = CORE  # every organisation; each widget gates itself

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="dashboard_layout", summary="My dashboard layout", responses={200: dict}
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(layout_body(request.user, _org()))

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="dashboard_layout_save",
        summary="Save my dashboard layout",
        request=dict,
        responses={200: dict},
    )
    def put(self, request: Request, org: Any) -> Response:
        organisation = _org()
        data = request.data if isinstance(request.data, dict) else {}
        try:
            save_layout(request.user, organisation, data.get("widgets"))
        except LayoutError as error:
            return _refused(error)
        return Response(layout_body(request.user, organisation))


class DashboardResetView(APIView):
    required_feature = CORE

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="dashboard_layout_reset",
        summary="Reset my dashboard to my role's default",
        request=None,
        responses={200: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        organisation = _org()
        reset_layout(request.user, organisation)
        return Response(layout_body(request.user, organisation))


def _settings(user: Any, organisation: Any, widget: WidgetType, query: Any) -> dict[str, Any]:
    layout = layout_for(user, organisation)
    stored = next(
        (item["settings"] for item in visible_widgets(layout) if item["key"] == widget.key),
        widget.default_settings(),
    )
    asked = {}
    for name, (_default, _check) in widget.settings.items():
        if name in query and name != "accounts":
            value: Any = query.get(name)
            asked[name] = int(value) if str(value).isdigit() else value
    try:
        return widget.clean_settings({**stored, **asked})
    except ValueError:
        return dict(stored)


def widget_body(key: str, user: Any, organisation: Any, settings: dict[str, Any]) -> dict[str, Any]:
    """One widget's figures (module docstring)."""
    from django.utils import timezone

    from numo9.contacts.models import organisation_today

    from .attention import approvals, exceptions
    from .data import SERVICES, widget_data
    from .deadlines import deadlines

    if key in SERVICES:
        return widget_data(key, organisation, user, settings)
    day = organisation_today(organisation)
    if key == "deadlines":
        body = deadlines(organisation, day)
    elif key == "exceptions":
        body = exceptions(organisation)
    elif key == "approvals":
        body = approvals(user, organisation)
    else:  # pragma: no cover — every library widget has a service
        raise NotFound(_("There's no such widget."))
    return {
        "widget": key,
        "as_of": day.isoformat(),
        "computed_at": timezone.now().isoformat(),
        **body,
    }


class WidgetDataView(APIView):
    required_feature = CORE  # gated per widget, answered as the widget's gate (402)

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="dashboard_widget",
        summary="One dashboard widget's figures, or its gate",
        responses={200: dict, 402: dict},
    )
    def get(self, request: Request, org: Any, key: str) -> Response:
        organisation = _org()
        widget = LIBRARY.get(key)
        if widget is None:
            raise NotFound(_("There's no such widget."))
        state = widget_state(widget, request.user, organisation)
        if state == "gated":
            product = product_of(widget.feature)
            return Response(
                {
                    "code": "dashboard.widget.gated",
                    "gated": True,
                    "widget": key,
                    "feature": widget.feature,
                    "product": product,
                    "product_name": product_name(product),
                    "packages": packages_with(product),
                    "detail": _("%(widget)s comes with %(product)s.")
                    % {"widget": widget.name, "product": product_name(product)},
                },
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )
        if state == "forbidden":
            return Response(
                {
                    "code": "dashboard.widget.forbidden",
                    "widget": key,
                    "permission": PERMISSIONS.get(key, ""),
                    "detail": _("Your role doesn't include what %(widget)s shows.")
                    % {"widget": widget.name},
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        settings = _settings(request.user, organisation, widget, request.query_params)
        return Response(widget_body(key, request.user, organisation, settings))

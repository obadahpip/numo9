"""Client portal API (O-05), under ``/api/v1/``.

Organisation-scoped (``o/<org>/portal/…``: tenant sweep), every view behind ``PortalMember``
(``access.py``) — a person without portal access to the organisation gets **404**:

- ``GET o/<org>/portal/session`` — who is in the portal (O-05-T02): the organisation, the person
  and their role, whether a practice serves the organisation (practice sections are hidden with an
  explanation otherwise), its commercial ``state`` (U-03: mode, reason, package, trial days, grace
  end — the gate panels and banners, O-05-T14 / T15) and the "view as client" state.
- ``GET o/<org>/portal/invoices`` and ``GET o/<org>/portal/invoices/<id>?revision=n`` — the
  invoices at their current revision with the superseded ones, and one revision as issued
  (O-05-T06, ``invoices.py``; ``sales.invoices.view``, ``accounting.sales_invoices.read``). The
  pay link is created with the P-02 endpoint (``invoices/<id>/online-payments/links``).
- ``GET o/<org>/portal/taxes`` — tax payments (O-05-T07): G-09 ``widget.portal_summary`` (taxes
  due — the dashboard tile's figures — and the payments awaiting approval with whether this person
  may approve each) plus ``may_approve`` / ``may_pay``; ``tax.payments.view``,
  ``tax.payments.read``. Approving and paying go through the G-09 API (the same checks: limits,
  never the initiator, step-up).
- ``GET o/<org>/portal/loans`` — loans [v2.1] (O-05-T08, ``loans.py``): balance, next payment,
  interest year to date — the FN-05 reports' figures; ``finance.loans.view``,
  ``finance.reports.read``.
- ``GET o/<org>/portal/account`` — the subscription & package panel (O-05-T09, ``account.py``):
  the U-03 entitlements, the U-04 billing overview, the founding slot and the product / feature
  matrix; ``organisation.billing.view`` (owners), ``portal.home.read`` (a read: open while the
  organisation is read-only).
- ``GET o/<org>/portal/signatures``, ``GET signatures/<id>``, ``POST signatures/<id>/sign``
  ``{consent, typed_name}`` — engagement letters to sign and signed, with consent text and
  evidence (O-05-T12, ``signatures.py``); an Owner signs: the O-02 flow (engaged).
- ``POST / DELETE o/<org>/portal/view-as`` — practice staff start / end "view as client"
  (O-05-T16, ``viewas.py``): read-only, audited; 404 for anyone who may not.
- ``GET / PUT o/<org>/portal/notifications`` — the person's notification choices per event type
  (O-05-T17, ``preferences.py``): ``{event_type, in_app?, email?}``.
- ``PUT o/<org>/portal/language`` ``{locale}`` — the person's language (en-ca / fr-ca): the portal,
  emails and documents use it (O-05-T18); audited.
- ``GET o/<org>/portal/home`` — "What needs you" (O-05-T04, ``home.home``): the action feed, the
  KPI tiles (cash, owed to you, to pay, next deadline — each available / gated / forbidden), the
  mini-calendar data and the navigation counts.

Not organisation-scoped (the signed-in person's own memberships, exempt like ``me/``):

- ``GET me/portal-organisations`` — the organisations whose portal the person may open (the
  portal's organisation switcher), by name.
"""

from __future__ import annotations

from typing import Any, cast

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import RequiresFeature
from numo9.entitlements.drf import ReadOnlyGuard
from numo9.rbac.drf import AUTHENTICATED, RequiresPermission, requires_permission
from numo9.sales.models import Invoice
from numo9.tenancy.models import OrganisationRole, PracticeAssignment

from .access import PortalAccess, PortalMember, portal_memberships, portal_of

#: Every organisation role has it (``rbac.system_roles``): the portal is for every member.
VIEW = "organisation.profile.view"
HOME = "portal.home.read"


class PortalView(APIView):
    """Base of the portal's organisation views. ``RequiresPermission`` first, as on every other
    organisation route (A-03, the RBAC matrix): anonymous → unauthenticated, a stranger → the 404
    of an unknown organisation, a member or practice role without the section's permission → 403
    ``permission.denied``. Then ``PortalMember``: anyone else without portal access — a member
    whose portal access is off, practice staff not viewing as the client — gets 404 before any
    402 (O-05-T19)."""

    permission_classes = [RequiresPermission, PortalMember, ReadOnlyGuard, RequiresFeature]


def role_label(role: str | None) -> str | None:
    if role is None:
        return None
    return str(OrganisationRole(role).label) if role in OrganisationRole.values else role


def organisation_payload(access: PortalAccess) -> dict[str, Any]:
    org = access.organisation
    return {
        "id": str(org.public_id),
        "name": org.name,
        "status": org.status,
        "time_zone": org.time_zone,
        "locale": org.locale,
    }


def practices_of(access: PortalAccess) -> list[dict[str, str]]:
    """The practices actively serving the organisation (name only: the client's view)."""
    rows = (
        PracticeAssignment.objects.filter(organisation=access.organisation, active=True)
        .select_related("practice")
        .order_by("practice__name")
    )
    return [{"id": str(a.practice.public_id), "name": a.practice.name} for a in rows]


def state_payload(access: PortalAccess) -> dict[str, Any]:
    """The organisation's commercial state (U-03 entitlements_data) for the gate panels and the
    trial / grace / read-only banners (O-05-T14, T15)."""
    from numo9.entitlements.presenter import entitlements_data

    state = entitlements_data(access.organisation)
    keep = (
        "mode",
        "reason",
        "since",
        "package",
        "package_name",
        "status",
        "trial_ends_at",
        "trial_days_left",
        "grace_until",
    )
    return {name: state.get(name) for name in keep}


def session_payload(access: PortalAccess) -> dict[str, Any]:
    user = access.user
    return {
        "organisation": organisation_payload(access),
        "person": {
            "id": str(user.public_id),
            "name": user.name,
            "role": access.role,
            "role_label": role_label(access.role),
            "locale": getattr(user, "locale", "") or "en-ca",
        },
        "practices": practices_of(access),
        "state": state_payload(access),
        "view_as": (
            {
                "practice": access.practice.name if access.practice else None,
                "read_only": True,
            }
            if access.view_as
            else None
        ),
    }


class PortalSessionSerializer(serializers.Serializer[Any]):
    organisation = serializers.DictField()
    person = serializers.DictField()
    practices = serializers.ListField(child=serializers.DictField())
    state = serializers.DictField()
    view_as = serializers.DictField(allow_null=True)


class PortalSessionView(PortalView):
    required_feature = HOME

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_session",
        summary="Who is in the client portal of this organisation (404 without portal access)",
        responses=PortalSessionSerializer,
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(session_payload(portal_of(request)))


class PortalHomeSerializer(serializers.Serializer[Any]):
    as_of = serializers.DateField()
    feed = serializers.DictField()
    kpis = serializers.ListField(child=serializers.DictField())
    calendar = serializers.DictField(allow_null=True)
    counts = serializers.DictField()


class PortalHomeView(PortalView):
    required_feature = HOME

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_home",
        summary="What needs you: the action feed, KPI tiles and the deadlines calendar",
        responses=PortalHomeSerializer,
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import organisation_today

        from .home import home

        access = portal_of(request)
        organisation = access.organisation
        return Response(home(organisation, request.user, organisation_today(organisation)))


INVOICES_VIEW = "sales.invoices.view"
INVOICES_READ = "accounting.sales_invoices.read"


class PortalInvoiceListSerializer(serializers.Serializer[Any]):
    invoices = serializers.ListField(child=serializers.DictField())


class PortalInvoiceListView(PortalView):
    required_feature = INVOICES_READ

    @requires_permission(INVOICES_VIEW)
    @extend_schema(
        operation_id="portal_invoices",
        summary="Invoices at their current revision, with the versions they replaced",
        responses=PortalInvoiceListSerializer,
    )
    def get(self, request: Request, org: Any) -> Response:
        from .invoices import invoice_rows

        access = portal_of(request)
        return Response({"invoices": invoice_rows(access.organisation, request.user)})


class PortalInvoiceDetailView(PortalView):
    required_feature = INVOICES_READ
    queryset = Invoice._base_manager.none()  # the tenant sweep's model

    @requires_permission(INVOICES_VIEW)
    @extend_schema(
        operation_id="portal_invoice",
        summary="One invoice revision as issued (superseded ones are read-only)",
        parameters=[OpenApiParameter("revision", int)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .invoices import revision_view

        invoice = Invoice.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
        if invoice is None:
            raise NotFound
        raw = request.query_params.get("revision")
        try:
            wanted = int(raw) if raw not in (None, "") else None
        except ValueError:
            raise NotFound from None
        body = revision_view(invoice, wanted)
        if body is None:
            raise NotFound
        return Response(body)


class PortalTaxesView(PortalView):
    required_feature = "tax.payments.read"

    @requires_permission("tax.payments.view")
    @extend_schema(
        operation_id="portal_taxes",
        summary="Taxes due and the tax payments waiting for approval",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import organisation_today
        from numo9.rbac.resolver import has_perm
        from numo9.taxpayments.widget import portal_summary

        organisation = portal_of(request).organisation
        body = portal_summary(organisation, request.user, organisation_today(organisation))
        body["may_approve"] = has_perm(request.user, organisation, "tax.payments.approve")
        body["may_pay"] = has_perm(request.user, organisation, "tax.payments.initiate")
        return Response(body)


class PortalLoansView(PortalView):
    required_feature = "finance.reports.read"

    @requires_permission("finance.loans.view")
    @extend_schema(
        operation_id="portal_loans",
        summary="Loans: balance, next payment and interest this financial year (FN-05 figures)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import organisation_today

        from .loans import loan_rows

        organisation = portal_of(request).organisation
        return Response(loan_rows(organisation, organisation_today(organisation)))


class PortalAccountView(PortalView):
    required_feature = HOME

    @requires_permission("organisation.billing.view")
    @extend_schema(
        operation_id="portal_account",
        summary="Your Numo9 package: products, renewal, trial, founding badge, matrix, invoices",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .account import account

        return Response(account(portal_of(request).organisation))


def _language(request: Request) -> str:
    from django.utils import translation

    return translation.get_language() or "en-ca"


class PortalSignatureListView(PortalView):
    required_feature = "portal.requests.read"

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_signatures",
        summary="Engagement letters to sign and signed, with consent text and evidence",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.practice.signature_flow import is_owner

        from .signatures import letters

        access = portal_of(request)
        body = letters(access.organisation, _language(request))
        body["may_sign"] = is_owner(request.user, access.organisation)
        return Response(body)


class PortalSignatureView(PortalView):
    required_feature = "portal.requests.read"

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_signature",
        summary="One engagement letter with its consent text or signature evidence",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.practice.signature_flow import is_owner

        from .signatures import find, row

        access = portal_of(request)
        letter = find(access.organisation, public_id)
        if letter is None:
            raise NotFound
        body = row(letter, _language(request))
        body["may_sign"] = is_owner(request.user, access.organisation)
        return Response(body)


class SignSerializer(serializers.Serializer[Any]):
    consent = serializers.BooleanField()
    typed_name = serializers.CharField(max_length=300, allow_blank=True)


class PortalSignView(PortalView):
    required_feature = "portal.requests.write"

    @requires_permission(VIEW)  # an Owner signs (checked by the flow)
    @extend_schema(
        operation_id="portal_signature_sign",
        summary="Sign an engagement letter: consent and typed name (Owner)",
        request=SignSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from django.core.exceptions import ValidationError

        from numo9.audit.context import client_ip

        from .signatures import find, row, sign

        access = portal_of(request)
        letter = find(access.organisation, public_id)
        if letter is None:
            raise NotFound
        payload = SignSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            signed = sign(
                letter,
                request.user,
                typed_name=payload.validated_data["typed_name"],
                consent=payload.validated_data["consent"],
                ip=client_ip(request),
                user_agent=str(request.META.get("HTTP_USER_AGENT", "")),
            )
        except ValidationError as error:
            code = error.code or "portal.signature.refused"
            if code == "practice.signature.not_owner":
                raise PermissionDenied(detail=error.messages[0], code=code) from None
            if code in ("practice.signature.consent", "portal.signature.typed_name"):
                field = "consent" if code == "practice.signature.consent" else "typed_name"
                return Response(
                    {field: [error.messages[0]], "code": code, "detail": error.messages[0]},
                    status=400,
                )
            return Response({"detail": error.messages[0], "code": code}, status=409)
        signed.refresh_from_db()
        return Response(
            row(find(access.organisation, signed.public_id) or signed, _language(request))
        )


class PortalViewAsView(APIView):
    """Not behind ``PortalMember``: practice staff aren't portal members — ``viewas`` checks they
    serve the organisation (404 otherwise)."""

    required_feature = HOME
    allowed_when_read_only = True  # only the session changes: viewing stays open

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_view_as_start",
        summary="View this organisation's portal as the client (practice staff; read-only)",
        request=None,
        responses={200: PortalSessionSerializer},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.context import current_org

        from .access import resolve
        from .viewas import start

        organisation = current_org()
        if organisation is None or start(request, organisation) is None:
            raise NotFound
        access = resolve(request, organisation)
        if access is None:
            raise NotFound
        return Response(session_payload(access))

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_view_as_stop",
        summary="Stop viewing the portal as the client",
        request=None,
        responses={204: None},
    )
    def delete(self, request: Request, org: Any) -> Response:
        from numo9.tenancy.context import current_org

        from .viewas import stop

        organisation = current_org()
        if organisation is None or not stop(request, organisation):
            raise NotFound
        return Response(status=204)


class PreferenceWriteSerializer(serializers.Serializer[Any]):
    event_type = serializers.CharField(max_length=32)
    in_app = serializers.BooleanField(required=False, allow_null=True, default=None)
    email = serializers.BooleanField(required=False, allow_null=True, default=None)


class PortalNotificationsView(PortalView):
    required_feature = HOME
    allowed_when_read_only = True  # the person's own settings, not the organisation's data

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_notification_preferences",
        summary="My notification choices per event type (in the app, by email)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .preferences import preferences

        access = portal_of(request)
        return Response({"preferences": preferences(request.user, access.organisation)})

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_notification_preference_set",
        summary="Turn one event type on or off, in the app or by email",
        request=PreferenceWriteSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .models import PortalEventType
        from .preferences import set_preference

        access = portal_of(request)
        payload = PreferenceWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        if values["event_type"] not in PortalEventType.values:
            raise serializers.ValidationError({"event_type": ["unknown"]})
        row = set_preference(
            request.user,
            access.organisation,
            values["event_type"],
            in_app=values["in_app"],
            email=values["email"],
        )
        return Response(row)


class LanguageSerializer(serializers.Serializer[Any]):
    locale = serializers.ChoiceField(choices=["en-ca", "fr-ca"])


class PortalLanguageView(PortalView):
    required_feature = HOME
    allowed_when_read_only = True  # the person's own setting

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_language",
        summary="Set my language (the portal, emails and documents)",
        request=LanguageSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from numo9.audit.service import record

        payload = LanguageSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        from numo9.accounts.models import User

        user = cast(User, request.user)
        before = user.locale
        wanted = payload.validated_data["locale"]
        if before != wanted:
            user.locale = wanted
            user.save(update_fields=["locale"])
            record(
                "accounts.user.locale_changed",
                obj=user,
                organisation=portal_of(request).organisation,
                changes={"locale": [before, wanted]},
                actor=user,
            )
        return Response({"locale": wanted})


class MyPortalOrganisationSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    status = serializers.CharField()
    role = serializers.CharField()
    role_label = serializers.CharField()


class MyPortalOrganisationsView(APIView):
    @requires_permission(AUTHENTICATED)  # the signed-in person's own memberships
    @extend_schema(
        operation_id="me_portal_organisations",
        summary="Organisations whose client portal I may open",
        responses=MyPortalOrganisationSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        rows = [
            {
                "id": str(m.organisation.public_id),
                "name": m.organisation.name,
                "status": m.organisation.status,
                "role": m.role,
                "role_label": role_label(m.role),
            }
            for m in portal_memberships(request.user)
        ]
        return Response(rows)

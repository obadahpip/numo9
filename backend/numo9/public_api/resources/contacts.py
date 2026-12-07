"""Contacts (W-01-T13): list, read, create, non-destructive PATCH and upsert by external id.

- ``GET /contacts`` (status active / archived, role, updated_since; keyset pages),
  ``GET /contacts/{id}`` — with ``ETag``;
- ``POST /contacts`` — create (the web app's rules and numbering: ``numo9.contacts.api``);
- ``PATCH /contacts/{id}`` — **non-destructive**: only the fields sent change; people and
  addresses sent are merged — a row with an ``id`` is updated, a person without one is matched
  by email (else by name) and an address by its kind, anything else is added — and rows not
  sent are **kept** (the internal API's PATCH replaces the lists; integrations must not delete
  data they don't know about). ``If-Match`` honoured (412 when stale);
- ``PUT /contacts/external/{external_id}`` — **upsert** on the stable id of the contact in the
  caller's system: created (201) when no contact has it, else merged like PATCH (200). The body
  reports ``changes`` — the fields that actually changed; sending the same body again changes
  nothing (``changes: []``), writes nothing and leaves ``updated_at`` and the audit log alone.

Writes run in one transaction through the same model rules as the web app (``Contact.save`` /
``ContactPerson.save`` / ``Address.save`` and ``numo9.contacts.api._apply``).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Prefetch, Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.audit.mixins import raw_state
from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import (
    ADDRESS_FIELDS,
    PERSON_FIELDS,
    ContactWriteSerializer,
    _apply,
    drf_errors,
)
from numo9.contacts.models import Address, Contact, ContactPerson, ContactRole, ContactStatus
from numo9.contacts.permissions import CONTACTS_MANAGE, CONTACTS_VIEW
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import check_if_match, etag_of, list_parameters, one, page_of

READ, WRITE = "accounting.contacts.read", "accounting.contacts.write"
SCOPES = {
    "GET": "accounting:read",
    "POST": "accounting:write",
    "PATCH": "accounting:write",
    "PUT": "accounting:write",
}
FILTERS = Filters(
    statuses={
        "active": Q(status=ContactStatus.ACTIVE),
        "archived": Q(status=ContactStatus.ARCHIVED),
    }
)


class ContactPersonSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    first_name = serializers.CharField(allow_blank=True)
    last_name = serializers.CharField(allow_blank=True)
    email = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)
    job_title = serializers.CharField(allow_blank=True)
    is_primary = serializers.BooleanField()
    include_in_emails = serializers.BooleanField()


class ContactAddressSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    kind = serializers.CharField()
    attention = serializers.CharField(allow_blank=True)
    line1 = serializers.CharField(allow_blank=True)
    line2 = serializers.CharField(allow_blank=True)
    city = serializers.CharField(allow_blank=True)
    province = serializers.CharField(allow_blank=True)
    region = serializers.CharField(allow_blank=True)
    postal_code = serializers.CharField(allow_blank=True)
    country = serializers.CharField(allow_blank=True)


class ContactSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    external_id = serializers.CharField(allow_blank=True)
    number = serializers.CharField(allow_blank=True)
    display_name = serializers.CharField()
    legal_name = serializers.CharField(allow_blank=True)
    roles = serializers.ListField(child=serializers.CharField())
    status = serializers.CharField()
    currency = serializers.CharField()
    language = serializers.CharField()
    bn = serializers.CharField(allow_blank=True)
    tax_id = serializers.CharField(allow_blank=True)
    credit_limit = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, coerce_to_string=True
    )
    people = serializers.SerializerMethodField()
    addresses = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    @extend_schema_field(ContactPersonSerializer(many=True))
    def get_people(self, contact: Contact) -> list[dict[str, Any]]:
        rows = [p for p in contact.people.all() if p.deleted_at is None]
        return list(ContactPersonSerializer(rows, many=True).data)

    @extend_schema_field(ContactAddressSerializer(many=True))
    def get_addresses(self, contact: Contact) -> list[dict[str, Any]]:
        rows = [a for a in contact.addresses.all() if a.deleted_at is None]
        return list(ContactAddressSerializer(rows, many=True).data)


class ContactInSerializer(ContactWriteSerializer):
    """What a public write accepts: the web app's contact fields plus ``external_id``."""

    external_id = serializers.CharField(max_length=64, allow_blank=True, required=False)


def _rows() -> QuerySet[Contact]:
    return Contact.objects.filter(deleted_at__isnull=True).prefetch_related(
        Prefetch("people", queryset=ContactPerson.objects.filter(deleted_at__isnull=True)),
        Prefetch("addresses", queryset=Address.objects.filter(deleted_at__isnull=True)),
    )


def body(contact: Contact) -> dict[str, Any]:
    return dict(ContactSerializer(contact).data)


def respond(contact: Contact, status: int = 200, changes: list[str] | None = None) -> Response:
    fresh = one(_rows(), contact.public_id)
    data = body(fresh)
    if changes is not None:
        data["changes"] = changes
    response = Response(data, status=status)
    response["ETag"] = etag_of(fresh)
    return response


# ---- merging (non-destructive) --------------------------------------------------------------


def _match(existing: list[Any], row: dict[str, Any], kind: str) -> Any:
    if row.get("id"):
        found = next((item for item in existing if item.public_id == row["id"]), None)
        if found is None:
            raise ValidationError({kind: [_("This row doesn't belong to the contact.")]})
        return found
    if kind == "addresses":
        return next((a for a in existing if a.kind == row.get("kind")), None)
    email = (row.get("email") or "").strip().lower()
    if email:
        return next((p for p in existing if (p.email or "").strip().lower() == email), None)
    name = (
        (row.get("first_name") or "").strip().lower(),
        (row.get("last_name") or "").strip().lower(),
    )
    if any(name):
        return next(
            (
                p
                for p in existing
                if ((p.first_name or "").strip().lower(), (p.last_name or "").strip().lower())
                == name
            ),
            None,
        )
    return None


def _merge_rows(
    contact: Contact, model: Any, rows: list[dict[str, Any]], fields: tuple[str, ...], key: str
) -> list[str]:
    existing = list(model.objects.filter(contact=contact, deleted_at__isnull=True).order_by("pk"))
    changed: list[str] = []
    for index, row in enumerate(rows):
        item = _match(existing, row, key)
        is_new = item is None
        if is_new:
            item = model(organisation=contact.organisation, contact=contact)
        before = {f: getattr(item, f) for f in fields}
        for field in fields:
            if field in row:
                setattr(item, field, row[field])
        if not is_new and before == {f: getattr(item, f) for f in fields}:
            continue
        try:
            item.save()
        except DjangoValidationError as error:
            raise drf_errors(error, prefix=f"{key}[{index}].") from None
        if is_new:
            existing.append(item)
        changed.append(f"{key}[{index}]")
    return changed


def merge(contact: Contact, data: dict[str, Any], creating: bool = False) -> list[str]:
    """Apply ``data`` to ``contact`` without removing anything not sent; returns what changed."""
    people = data.pop("people", None)
    addresses = data.pop("addresses", None)
    external_id = data.pop("external_id", None)
    with transaction.atomic():
        before = {} if creating else raw_state(contact)
        if external_id is not None:
            contact.external_id = external_id.strip()
        _apply(contact, data)
        after = raw_state(contact)
        changed = sorted(k for k in after if k != "__deleted__" and before.get(k) != after[k])
        if creating or changed:
            try:
                contact.save()
            except DjangoValidationError as error:
                raise drf_errors(error) from None
        if people is not None:
            changed += _merge_rows(contact, ContactPerson, people, PERSON_FIELDS, "people")
        if addresses is not None:
            changed += _merge_rows(contact, Address, addresses, ADDRESS_FIELDS, "addresses")
        if creating or changed:
            from numo9.public_api.events import contact_updated

            contact_updated(contact, changed, created=creating)  # T21: re-upsert → no event
    return changed


def _validated(request: Request, partial: bool) -> dict[str, Any]:
    incoming = ContactInSerializer(data=request.data, partial=partial)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _create(request: Request, data: dict[str, Any]) -> Contact:
    if not data.get("display_name"):
        raise ValidationError({"display_name": [_("Enter the contact's name.")]})
    contact = Contact(organisation=current_org())
    contact.created_by_id = getattr(request.user, "pk", None)
    merge(contact, data, creating=True)
    return contact


# ---- views -------------------------------------------------------------------------------------


class ContactList(PublicAPIView):
    queryset = Contact._base_manager.none()
    required_scope = SCOPES

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contacts_list",
        summary="Contacts",
        parameters=[
            *list_parameters(["active", "archived"]),
            OpenApiParameter("role", str, enum=list(ContactRole.values)),
        ],
        responses={200: page_of(ContactSerializer, "Contact")},
        tags=["Contacts"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        extra: dict[str, Any] = {}
        role = request.query_params.get("role")
        if role:
            if role not in ContactRole.values:
                raise ValidationError({"role": [_("Unknown role.")]})
            rows = rows.filter(roles__contains=[role])
            extra["role"] = role
        return paginate(request, rows, body, FILTERS, extra)

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contacts_create",
        summary="Add a contact",
        request=ContactInSerializer,
        responses={201: ContactSerializer},
        tags=["Contacts"],
    )
    def post(self, request: Request) -> Response:
        return respond(_create(request, _validated(request, partial=False)), status=201)


class ContactDetail(PublicAPIView):
    queryset = Contact._base_manager.none()
    required_scope = SCOPES

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contacts_get",
        summary="One contact",
        responses={200: ContactSerializer},
        tags=["Contacts"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return respond(one(_rows(), public_id))

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contacts_update",
        summary="Change a contact (only the fields sent; people and addresses are merged)",
        request=ContactInSerializer,
        responses={200: ContactSerializer},
        parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER)],
        tags=["Contacts"],
    )
    def patch(self, request: Request, public_id: Any) -> Response:
        contact = one(_rows().select_for_update(of=("self",)), public_id)
        check_if_match(request, etag_of(contact))
        changes = merge(contact, _validated(request, partial=True))
        return respond(contact, changes=changes)


class ContactUpsert(PublicAPIView):
    queryset = Contact._base_manager.none()
    required_scope = SCOPES
    sweep_upsert = True  # the external id is the caller's key, not an object id (public sweep)

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contacts_upsert",
        summary="Create or update the contact with this external id (idempotent)",
        request=ContactInSerializer,
        responses={200: ContactSerializer, 201: ContactSerializer},
        tags=["Contacts"],
    )
    def put(self, request: Request, external_id: str) -> Response:
        data = _validated(request, partial=True)
        data["external_id"] = external_id
        with transaction.atomic():
            contact = (
                _rows().select_for_update(of=("self",)).filter(external_id=external_id).first()
            )
            if contact is None:
                created = _create(request, data)
                return respond(created, status=201, changes=["created"])
            check_if_match(request, etag_of(contact))
            changes = merge(contact, data)
        return respond(contact, changes=changes)

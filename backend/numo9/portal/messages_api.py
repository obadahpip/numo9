"""Portal messages API (O-05-T10).

Organisation side (``o/<org>/portal/…``, ``PortalMember``; feature ``portal.messages.read`` /
``.write``; ``organisation.profile.view`` — every member):

- ``GET threads`` — the organisation's threads, latest message first, each with its unread count
  for the person; ``unread`` total (the navigation badge); ``practices`` that serve the
  organisation;
- ``POST threads`` ``{subject, body, practice?, attachments?: [document id]}`` → 201 the thread;
- ``GET threads/<id>`` — the thread and its messages (attachments: name, size, type); marks it
  read;
- ``POST threads/<id>/messages`` ``{body, attachments?}`` → 201 the message.

Practice side (``practice/portal-threads``, not organisation-scoped — practice sweep; the person
must be a member of the practice, ``practice.profile.view``; feature ``practice.messages.*``):

- ``GET practice/portal-threads?practice=`` — threads with the practice of the organisations the
  person may work on, with unread counts;
- ``GET / POST practice/portal-threads/<id>`` — read (marks read) / reply ``{body, attachments?}``;
- ``POST practice/portal-threads`` ``{practice, organisation, subject, body}`` — start one.

A thread the person may not read is a 404, whichever side asks.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, Practice
from numo9.tenancy.permissions import PRACTICE_PROFILE_VIEW

from . import messages
from .access import portal_of
from .api import VIEW, PortalView, practices_of
from .models import PortalMessage, PortalThread

READ = "portal.messages.read"
WRITE = "portal.messages.write"
PRACTICE_READ = "practice.messages.read"
PRACTICE_WRITE = "practice.messages.write"


class MessageWriteSerializer(serializers.Serializer[Any]):
    body = serializers.CharField(max_length=20_000, allow_blank=True)
    attachments = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list, max_length=10
    )


class ThreadWriteSerializer(MessageWriteSerializer):
    subject = serializers.CharField(max_length=400, allow_blank=True)
    practice = serializers.UUIDField(required=False, allow_null=True, default=None)


class PracticeThreadWriteSerializer(ThreadWriteSerializer):
    organisation = serializers.UUIDField()


def _person(user: Any, thread: PortalThread) -> dict[str, Any]:
    return {
        "id": str(user.public_id),
        "name": user.name,
        "side": "practice" if messages.practice_side(user, thread) else "organisation",
    }


def thread_row(thread: PortalThread, user: Any) -> dict[str, Any]:
    with org_context(thread.organisation):
        last = (
            PortalMessage.objects.filter(thread=thread, deleted_at__isnull=True)
            .select_related("author")
            .order_by("-created_at", "-pk")
            .first()
        )
    return {
        "id": str(thread.public_id),
        "subject": thread.subject,
        "organisation": {
            "id": str(thread.organisation.public_id),
            "name": thread.organisation.name,
        },
        "practice": (
            {"id": str(thread.practice.public_id), "name": thread.practice.name}
            if thread.practice
            else None
        ),
        "last_message_at": thread.last_message_at.isoformat() if thread.last_message_at else None,
        "last_message": (
            {"author": last.author.name, "excerpt": last.body[:140]} if last is not None else None
        ),
        "unread": messages.unread(thread, user),
    }


def message_row(message: PortalMessage, thread: PortalThread) -> dict[str, Any]:
    with org_context(thread.organisation):
        files = list(message.attachments.all())
    return {
        "id": str(message.public_id),
        "author": _person(message.author, thread),
        "body": message.body,
        "created_at": message.created_at.isoformat(),
        "attachments": [
            {"id": str(d.public_id), "name": d.name, "size": d.size, "mime": d.mime} for d in files
        ],
    }


def thread_detail(thread: PortalThread, user: Any) -> dict[str, Any]:
    with org_context(thread.organisation):
        rows = list(
            PortalMessage.objects.filter(thread=thread, deleted_at__isnull=True)
            .select_related("author")
            .prefetch_related("attachments")
            .order_by("created_at", "pk")
        )
        body = {**thread_row(thread, user), "messages": [message_row(m, thread) for m in rows]}
    messages.mark_read(thread, user)
    body["unread"] = 0
    return body


def _invalid(error: ValidationError) -> serializers.ValidationError:
    return serializers.ValidationError(error.message_dict)


# ---- organisation side -------------------------------------------------------------------------


def _org_thread(organisation: Organisation, public_id: Any) -> PortalThread:
    with org_context(organisation):
        thread: PortalThread | None = (
            PortalThread.objects.filter(public_id=public_id, deleted_at__isnull=True)
            .select_related("organisation", "practice")
            .first()
        )
    if thread is None:
        raise NotFound
    return thread


class PortalThreadListView(PortalView):
    required_feature = {"GET": READ, "POST": WRITE}

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_threads",
        summary="The organisation's message threads with unread counts",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        access = portal_of(request)
        with org_context(access.organisation):
            threads = list(
                PortalThread.objects.filter(deleted_at__isnull=True)
                .select_related("organisation", "practice")
                .order_by("-last_message_at", "-pk")[:200]
            )
        rows = [thread_row(t, request.user) for t in threads]
        return Response(
            {
                "threads": rows,
                "unread": sum(r["unread"] for r in rows),
                "practices": practices_of(access),
            }
        )

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_thread_start",
        summary="Start a conversation with the accountant",
        request=ThreadWriteSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        access = portal_of(request)
        payload = ThreadWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        practice = None
        if values["practice"]:
            practice = Practice.objects.filter(public_id=values["practice"]).first()
            if practice is None:
                raise serializers.ValidationError({"practice": [str(_unknown_practice())]})
        try:
            thread = messages.start_thread(
                access.organisation,
                request.user,
                values["subject"],
                values["body"],
                practice=practice,
                attachments=values["attachments"],
            )
        except ValidationError as error:
            raise _invalid(error) from None
        return Response(thread_detail(thread, request.user), status=201)


def _unknown_practice() -> str:
    from django.utils.translation import gettext as _

    return _("That practice doesn't serve this organisation.")


class PortalThreadDetailView(PortalView):
    required_feature = READ
    queryset = PortalThread._base_manager.none()  # the tenant sweep's model

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_thread",
        summary="A thread and its messages (marks it read)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        thread = _org_thread(portal_of(request).organisation, public_id)
        return Response(thread_detail(thread, request.user))


class PortalThreadMessagesView(PortalView):
    required_feature = WRITE
    queryset = PortalThread._base_manager.none()

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="portal_thread_post",
        summary="Write in a thread",
        request=MessageWriteSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        thread = _org_thread(portal_of(request).organisation, public_id)
        payload = MessageWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            message = messages.post(
                thread,
                request.user,
                payload.validated_data["body"],
                payload.validated_data["attachments"],
            )
        except ValidationError as error:
            raise _invalid(error) from None
        return Response(message_row(message, thread), status=201)


# ---- practice side ----------------------------------------------------------------------------

PRACTICE_PARAM = OpenApiParameter("practice", str, description="The practice's id")


def _practice(request: Request) -> Practice:
    from numo9.practice.api_common import practice_for

    return practice_for(request, PRACTICE_PROFILE_VIEW)


def _practice_thread(request: Request, public_id: Any) -> PortalThread:
    from numo9.practice.engagements import served_organisations

    practice = _practice(request)
    for organisation in served_organisations(practice, request.user):
        with org_context(organisation):
            thread: PortalThread | None = (
                PortalThread.objects.filter(
                    public_id=public_id, practice=practice, deleted_at__isnull=True
                )
                .select_related("organisation", "practice")
                .first()
            )
        if thread is not None and messages.may_read(request.user, thread):
            return thread
    raise NotFound


class PracticeThreadListView(APIView):
    required_feature = {"GET": PRACTICE_READ, "POST": PRACTICE_WRITE}

    @requires_permission(AUTHENTICATED)  # practice.profile.view (checked here)
    @checks_practice_permission(PRACTICE_PROFILE_VIEW.key)
    @extend_schema(
        operation_id="practice_portal_threads",
        summary="Message threads with the clients the person works on",
        parameters=[PRACTICE_PARAM],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        from numo9.practice.engagements import served_organisations

        practice = _practice(request)
        rows: list[dict[str, Any]] = []
        for organisation in served_organisations(practice, request.user).order_by("name"):
            with org_context(organisation):
                threads = list(
                    PortalThread.objects.filter(practice=practice, deleted_at__isnull=True)
                    .select_related("organisation", "practice")
                    .order_by("-last_message_at", "-pk")
                )
            rows.extend(thread_row(t, request.user) for t in threads)
        rows.sort(key=lambda r: r["last_message_at"] or "", reverse=True)
        return Response({"threads": rows, "unread": sum(r["unread"] for r in rows)})

    @requires_permission(AUTHENTICATED)  # practice.profile.view (checked here)
    @checks_practice_permission(PRACTICE_PROFILE_VIEW.key)
    @extend_schema(
        operation_id="practice_portal_thread_start",
        summary="Start a conversation with a client",
        request=PracticeThreadWriteSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        from numo9.practice.engagements import served_organisations

        practice = _practice(request)
        payload = PracticeThreadWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        organisation = (
            served_organisations(practice, request.user)
            .filter(public_id=values["organisation"])
            .first()
        )
        if organisation is None:
            raise NotFound
        try:
            thread = messages.start_thread(
                organisation,
                request.user,
                values["subject"],
                values["body"],
                practice=practice,
                attachments=values["attachments"],
            )
        except ValidationError as error:
            raise _invalid(error) from None
        return Response(thread_detail(thread, request.user), status=201)


class PracticeThreadDetailView(APIView):
    required_feature = {"GET": PRACTICE_READ, "POST": PRACTICE_WRITE}

    @requires_permission(AUTHENTICATED)  # practice.profile.view (checked here)
    @checks_practice_permission(PRACTICE_PROFILE_VIEW.key)
    @extend_schema(
        operation_id="practice_portal_thread",
        summary="A client thread and its messages (marks it read)",
        parameters=[PRACTICE_PARAM],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(thread_detail(_practice_thread(request, public_id), request.user))

    @requires_permission(AUTHENTICATED)  # practice.profile.view (checked here)
    @checks_practice_permission(PRACTICE_PROFILE_VIEW.key)
    @extend_schema(
        operation_id="practice_portal_thread_post",
        summary="Reply in a client thread",
        request=MessageWriteSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, public_id: Any) -> Response:
        thread = _practice_thread(request, public_id)
        payload = MessageWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            message = messages.post(
                thread,
                request.user,
                payload.validated_data["body"],
                payload.validated_data["attachments"],
            )
        except ValidationError as error:
            raise _invalid(error) from None
        return Response(message_row(message, thread), status=201)

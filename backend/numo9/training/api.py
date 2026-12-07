"""Training library API (T-03-T15), under ``/api/v1/training/``, for every signed-in person.

- ``GET training/sessions`` — every session: id, title, audience, roles, minutes, chapter
  count, whether a recording is published, whether *you* watched it;
- ``GET training/sessions/<id>`` — one session with its chapters (title, start second), the
  recording's video / captions / transcript / poster URLs (or ``recording: null``) and your
  watched flag;
- ``PUT / DELETE training/sessions/<id>/watched`` — tick / untick "watched" for you (audited).

The catalogue comes from ``catalogue.json`` (generated from ``docs/training``); recordings from
the ``NUMO9_TRAINING_VIDEOS`` setting. Unknown ids are 404.
"""

from __future__ import annotations

from typing import Any, cast

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.audit.service import record
from numo9.catalogue.drf import CORE
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from . import catalogue
from .models import TrainingWatch


class ChapterSerializer(serializers.Serializer[Any]):
    title = serializers.CharField()
    start = serializers.IntegerField(help_text="Seconds from the start of the recording")


class RecordingSerializer(serializers.Serializer[Any]):
    video = serializers.CharField()
    captions = serializers.CharField(required=False)
    transcript = serializers.CharField(required=False)
    poster = serializers.CharField(required=False)


class SessionRowSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    title = serializers.CharField()
    audience = serializers.CharField()
    core = serializers.ListField(child=serializers.CharField())
    optional = serializers.ListField(child=serializers.CharField())
    minutes = serializers.IntegerField()
    chapters = serializers.IntegerField()
    published = serializers.BooleanField()
    watched = serializers.BooleanField()


class SessionListSerializer(serializers.Serializer[Any]):
    sessions = SessionRowSerializer(many=True)


class SessionDetailSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    title = serializers.CharField()
    audience = serializers.CharField()
    minutes = serializers.IntegerField()
    script = serializers.CharField(help_text="Documentation path of the session's script")
    chapters = ChapterSerializer(many=True)
    recording = RecordingSerializer(allow_null=True)
    watched = serializers.BooleanField()


class WatchedSerializer(serializers.Serializer[Any]):
    watched = serializers.BooleanField()


def _user(request: Request) -> User:
    return cast(User, request.user)


def _watched(request: Request) -> set[str]:
    return set(
        TrainingWatch.objects.filter(user=_user(request)).values_list("session_id", flat=True)
    )


def _session(session_id: str) -> dict[str, Any]:
    found = catalogue.session(session_id)
    if found is None:
        raise NotFound
    return found


class SessionListView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="training_sessions_list",
        summary="The training library: sessions, roles, recording published, watched",
        responses=SessionListSerializer,
    )
    def get(self, request: Request) -> Response:
        watched = _watched(request)
        rows = [
            {
                "id": s["id"],
                "title": s["title"],
                "audience": s["audience"],
                "core": s["core"],
                "optional": s["optional"],
                "minutes": s["minutes"],
                "chapters": len(s["chapters"]),
                "published": catalogue.media(s["id"]) is not None,
                "watched": s["id"] in watched,
            }
            for s in catalogue.sessions()
        ]
        return Response({"sessions": rows})


class SessionDetailView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="training_sessions_get",
        summary="One training session with its chapters and recording",
        responses=SessionDetailSerializer,
    )
    def get(self, request: Request, session_id: str) -> Response:
        s = _session(session_id)
        return Response(
            {
                "id": s["id"],
                "title": s["title"],
                "audience": s["audience"],
                "minutes": s["minutes"],
                "script": s["script"],
                "chapters": s["chapters"],
                "recording": catalogue.media(s["id"]),
                "watched": s["id"] in _watched(request),
            }
        )


class WatchedView(APIView):
    required_feature = CORE

    def _set(self, request: Request, session_id: str, watched: bool) -> Response:
        s = _session(session_id)
        with transaction.atomic():
            if watched:
                _row, created = TrainingWatch.objects.get_or_create(
                    user=_user(request), session_id=s["id"]
                )
                changed = created
            else:
                changed = (
                    TrainingWatch.objects.filter(user=_user(request), session_id=s["id"]).delete()[
                        0
                    ]
                    > 0
                )
            if changed:
                record(
                    "training.session.watched" if watched else "training.session.unwatched",
                    organisation=None,
                    object_type="training.Session",
                    object_id=s["id"],
                    object_label=f"{s['id']} — {s['title']}",
                    actor=request.user,
                )
        return Response({"watched": watched})

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="training_sessions_watched_set",
        summary="Tick a training session as watched",
        request=None,
        responses=WatchedSerializer,
    )
    def put(self, request: Request, session_id: str) -> Response:
        return self._set(request, session_id, True)

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="training_sessions_watched_clear",
        summary="Remove the watched tick of a training session",
        request=None,
        responses=WatchedSerializer,
    )
    def delete(self, request: Request, session_id: str) -> Response:
        return self._set(request, session_id, False)

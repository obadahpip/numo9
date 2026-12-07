"""iCal routes (O-04-T13).

- ``GET /ical/<token>.ics`` — the feed itself (no sign-in: the token is the credential, read
  only); an unknown or revoked token answers 404. ``text/calendar; charset=utf-8``.
- ``GET / POST / DELETE /api/v1/practice/deadlines/ical?practice=…`` — the signed-in member's own
  feed: whether one is live (created, hint, last used); create a new one (revokes the previous —
  the answer carries the URL once); revoke it. ``practice.deadlines.view``.
"""

from __future__ import annotations

from typing import Any, cast

from django.http import Http404, HttpRequest, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_safe
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.practice.api_common import practice_for
from numo9.practice.services_api import PRACTICE_PARAM
from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.models import PracticeMember

from . import ical
from .api import FEATURES
from .permissions import DEADLINES_VIEW


@require_safe
def feed_view(request: HttpRequest, token: str) -> HttpResponse:
    feed = ical.feed_for(token)
    if feed is None:
        raise Http404
    body = ical.render(feed)
    type(feed).objects.unscoped(reason="iCal feed: last used").filter(pk=feed.pk).update(
        last_used_at=timezone.now()
    )
    response = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'inline; filename="numo9-deadlines.ics"'
    response["Cache-Control"] = "private, max-age=300"
    return response


class FeedSerializer(serializers.Serializer[Any]):
    live = serializers.BooleanField()
    created_at = serializers.DateTimeField(allow_null=True)
    hint = serializers.CharField(allow_blank=True)
    last_used_at = serializers.DateTimeField(allow_null=True)
    url = serializers.CharField(allow_null=True)


def _member(request: Request) -> PracticeMember:
    practice = practice_for(request, DEADLINES_VIEW)
    member = PracticeMember.objects.filter(
        practice=practice, user=cast(User, request.user), suspended_at__isnull=True
    ).first()
    if member is None:
        raise NotFound
    return member


def _body(feed: Any, url: str | None = None) -> dict[str, Any]:
    return {
        "live": feed is not None,
        "created_at": feed.created_at.isoformat() if feed else None,
        "hint": feed.hint if feed else "",
        "last_used_at": feed.last_used_at.isoformat() if feed and feed.last_used_at else None,
        "url": url,
    }


class FeedView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.deadlines.view (checked here)
    @checks_practice_permission(DEADLINES_VIEW.key)
    @extend_schema(
        operation_id="practice_deadlines_ical",
        summary="My iCal feed: is one live",
        parameters=[PRACTICE_PARAM],
        responses=FeedSerializer,
    )
    def get(self, request: Request) -> Response:
        return Response(_body(ical.live_feed(_member(request))))

    @requires_permission(AUTHENTICATED)  # practice.deadlines.view (checked here)
    @checks_practice_permission(DEADLINES_VIEW.key)
    @extend_schema(
        operation_id="practice_deadlines_ical_create",
        summary="Create my iCal feed (revokes the previous link); the URL is shown once",
        parameters=[PRACTICE_PARAM],
        request=None,
        responses={201: FeedSerializer},
    )
    def post(self, request: Request) -> Response:
        feed, token = ical.create_feed(_member(request), user=request.user)
        url = request.build_absolute_uri(f"/ical/{token}.ics")
        return Response(_body(feed, url), status=status.HTTP_201_CREATED)

    @requires_permission(AUTHENTICATED)  # practice.deadlines.view (checked here)
    @checks_practice_permission(DEADLINES_VIEW.key)
    @extend_schema(
        operation_id="practice_deadlines_ical_revoke",
        summary="Revoke my iCal feed",
        parameters=[PRACTICE_PARAM],
        responses={204: None},
    )
    def delete(self, request: Request) -> Response:
        ical.revoke_feed(_member(request), user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

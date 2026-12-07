"""Personal iCal feed of a staff member's deadlines (O-04-T13, EXTRA E4).

``create_feed(member, user=…)`` — a new read-only feed for the practice member (the member's
live feed, if any, is revoked first: "revoke and create new"); returns ``(feed, token)``. The
token (``secrets.token_urlsafe(32)``) is shown once — only its SHA-256 is stored, with a 4-letter
hint. ``revoke_feed(member)`` — the live feed's link answers 404 at once. Both are audited
(``deadlines.ical.created`` / ``deadlines.ical.revoked``, on the practice).

``feed_for(token)`` — the live feed of a token, or None (unknown, revoked, or the member is
suspended / no longer in the practice).

``render(feed, now)`` — RFC 5545 text: one all-day ``VEVENT`` per deadline of the organisations the
member serves **at the time of the request** (A-01 resolver — an assignment removed removes the
events on the next refresh), due from 30 days back to a year ahead; ``UID`` stable per
deadline (its public id), ``SUMMARY`` "<type> — <organisation>", ``DESCRIPTION`` with the
period, the status, the amount and the time (23:59 in the organisation's time zone), ``URL`` the
screen to act on. Lines end in CRLF and are folded at 75 octets; text is escaped.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import CalendarFeed, Deadline, DeadlineType

BACK_DAYS, AHEAD_DAYS = 30, 365
PRODID = "-//Numo9//Deadline calendar//EN"


def fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def create_feed(member: Any, *, user: Any = None) -> tuple[CalendarFeed, str]:
    from numo9.audit.service import record

    with transaction.atomic():
        revoke_feed(member, user=user)
        token = secrets.token_urlsafe(32)
        feed = CalendarFeed(
            practice=member.practice,
            member=member,
            token_hash=fingerprint(token),
            hint=token[-4:],
            created_by=_person(user),
        )
        feed.save()
        record(
            "deadlines.ical.created",
            obj=feed,
            organisation=None,
            practice=member.practice,
            actor=user,
            object_label=str(feed),
        )
    return feed, token


def live_feed(member: Any) -> CalendarFeed | None:
    found: CalendarFeed | None = (
        CalendarFeed.objects.for_practice(member.practice)
        .filter(member=member, revoked_at__isnull=True, deleted_at__isnull=True)
        .first()
    )
    return found


def revoke_feed(member: Any, *, user: Any = None) -> bool:
    from numo9.audit.service import record

    feed = live_feed(member)
    if feed is None:
        return False
    feed.revoked_at = timezone.now()
    feed.save(update_fields=["revoked_at", "updated_at"])
    record(
        "deadlines.ical.revoked",
        obj=feed,
        organisation=None,
        practice=member.practice,
        actor=user,
        object_label=str(feed),
    )
    return True


def feed_for(token: str) -> CalendarFeed | None:
    if not token or len(token) > 100:
        return None
    feed: CalendarFeed | None = (
        CalendarFeed.objects.unscoped(reason="iCal feed: the token names its practice")
        .filter(token_hash=fingerprint(token), revoked_at__isnull=True, deleted_at__isnull=True)
        .select_related("member__user", "practice")
        .first()
    )
    if (
        feed is None
        or feed.member.suspended_at is not None
        or feed.member.practice_id != (feed.practice_id)
    ):
        return None
    return feed


# ---- RFC 5545 ----------------------------------------------------------------------------------


def escape(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", r"\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Fold a content line at 75 octets (continuation lines start with a space)."""
    data = line.encode()
    if len(data) <= 75:
        return line
    parts: list[str] = []
    current = b""
    limit = 75
    for char in line:
        encoded = char.encode()
        if len(current) + len(encoded) > limit:
            parts.append(current.decode())
            current = b""
            limit = 74  # the leading space counts
        current += encoded
    parts.append(current.decode())
    return "\r\n ".join(parts)


def _stamp(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def _event(row: Deadline, now: dt.datetime) -> list[str]:
    from .api import links, local
    from .status import current

    label = str(DeadlineType(row.type).label)
    status = current(row, now)
    lines_ = [
        f"{row.label}" if row.label else "",
        f"{row.period_start:%Y-%m-%d} – {row.period_end:%Y-%m-%d}"
        if row.period_start and row.period_end
        else "",
        f"Status: {status}",
        f"Amount: {row.amount:.2f} CAD" if row.amount is not None else "",
        f"Due {local(row):%Y-%m-%d %H:%M} ({row.organisation.time_zone})",
    ]
    description = "\n".join(line for line in lines_ if line)
    target = links(row).get("source")
    out = [
        "BEGIN:VEVENT",
        f"UID:{row.public_id}@numo9",
        f"DTSTAMP:{_stamp(now)}",
        f"DTSTART;VALUE=DATE:{row.due_date:%Y%m%d}",
        f"DTEND;VALUE=DATE:{row.due_date + dt.timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{escape(f'{label} — {row.organisation.name}')}",
        f"DESCRIPTION:{escape(description)}",
        f"CATEGORIES:{escape(row.type)}",
        "TRANSP:TRANSPARENT",
    ]
    if target:
        out.append(f"URL:{settings.FRONTEND_URL}{target}")
    out.append("END:VEVENT")
    return out


def deadlines_of(feed: CalendarFeed, now: dt.datetime) -> list[Deadline]:
    from .api import scope

    today = now.date()
    return list(
        scope(feed.practice, feed.member.user)
        .filter(
            due_date__gte=today - dt.timedelta(days=BACK_DAYS),
            due_date__lte=today + dt.timedelta(days=AHEAD_DAYS),
        )
        .select_related("organisation")
        .order_by("due_date", "organisation__name", "type")
    )


def render(feed: CalendarFeed, now: dt.datetime | None = None) -> str:
    moment = now or timezone.now()
    name = f"Numo9 — {feed.practice.name}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(name)}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    for row in deadlines_of(feed, moment):
        lines.extend(_event(row, moment))
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"

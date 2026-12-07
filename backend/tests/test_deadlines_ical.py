"""O-04-T13 — iCal feed ``/ical/<token>.ics`` per staff member (read-only token, revocable)
[EXTRA E4]. Acceptance: the feed validates (RFC 5545 structure; ``icalendar`` when installed);
revoke → 404. Also: only the member's assigned organisations, re-read on every refresh."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.deadlines.custom import add_custom
from numo9.deadlines.ical import escape, fold
from numo9.tenancy.models import PracticeAssignment, PracticeMember
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.practice_helpers import EngagementWorld

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
API = "/api/v1/practice/deadlines/ical"


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    from numo9.practice import catalogue

    monkeypatch.setattr(catalogue, "today", lambda: day(2026, 6, 1))
    world = EngagementWorld()
    add_custom(world.maple, title="Call Ana; bring T2, GIFI", due_date=day(2026, 8, 3))
    add_custom(world.erable, title="Érable year-end", due_date=day(2026, 8, 4))
    return world


def check_rfc5545(text: str) -> list[dict[str, str]]:
    """Structural checks of RFC 5545 (CRLF, folding, nesting, required properties)."""
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    raw = text.split("\r\n")[:-1]
    assert all(len(line.encode()) <= 75 for line in raw), "a line longer than 75 octets"
    lines: list[str] = []
    for line in raw:  # unfold
        if line.startswith(" "):
            lines[-1] += line[1:]
        else:
            lines.append(line)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    props = {line.split(":", 1)[0] for line in lines}
    assert {"VERSION", "PRODID"} <= props
    events: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in lines[1:-1]:
        assert re.match(r"^[A-Z-]+(;[A-Z-]+=[^:]+)*:", line), line
        if line == "BEGIN:VEVENT":
            assert current is None
            current = {}
        elif line == "END:VEVENT":
            assert current is not None
            assert {"UID", "DTSTAMP", "DTSTART", "SUMMARY"} <= set(current)
            events.append(current)
            current = None
        elif current is not None:
            name, value = line.split(":", 1)
            current[name.split(";")[0]] = value
    assert current is None
    return events


@freeze_time("2026-07-20 15:00:00")
def test_feed_validates_and_revoke_gives_404(w: EngagementWorld) -> None:
    sam = _browser(w.sam)
    practice = str(w.firm.public_id)
    assert sam.get(API, {"practice": practice}).json()["live"] is False
    created = sam.post(f"{API}?practice={practice}")
    assert created.status_code == 201
    url = created.json()["url"]
    assert re.search(r"/ical/[A-Za-z0-9_-]{40,}\.ics$", url)
    path = url.split("testserver", 1)[1]
    feed = Client().get(path)  # no sign-in: the token is the credential
    assert feed.status_code == 200
    assert feed["Content-Type"] == "text/calendar; charset=utf-8"
    text = feed.content.decode()
    events = check_rfc5545(text)
    summaries = [e["SUMMARY"] for e in events]
    assert summaries == ["Custom — Maple & Pine Supply Co."]  # Sam's client only
    assert events[0]["DTSTART"] == "20260803"
    assert "Call Ana\\; bring T2\\, GIFI" in events[0]["DESCRIPTION"]

    status = sam.get(API, {"practice": practice}).json()
    assert status["live"] is True and status["last_used_at"] and status["url"] is None
    assert sam.delete(f"{API}?practice={practice}").status_code == 204
    assert Client().get(path).status_code == 404  # revoked: at once
    again = sam.post(f"{API}?practice={practice}").json()["url"].split("testserver", 1)[1]
    assert again != path and Client().get(again).status_code == 200
    assert sam.post(f"{API}?practice={practice}").status_code == 201  # rotate
    assert Client().get(again).status_code == 404  # the previous link is revoked
    actions = list(
        AuditEvent.objects.unscoped(reason="test: practice audit events")
        .filter(action__startswith="deadlines.ical.")
        .values_list("action", flat=True)
    )
    assert actions.count("deadlines.ical.created") == 3
    assert actions.count("deadlines.ical.revoked") == 2


@freeze_time("2026-07-20 15:00:00")
def test_feed_follows_assignments_and_membership(w: EngagementWorld) -> None:
    practice = str(w.firm.public_id)
    admin_url = _browser(w.admin_user).post(f"{API}?practice={practice}").json()["url"]
    path = admin_url.split("testserver", 1)[1]
    events = check_rfc5545(Client().get(path).content.decode())
    assert len(events) == 2  # the admin serves both clients
    PracticeAssignment.objects.filter(practice=w.firm, organisation=w.erable).update(active=False)
    assert len(check_rfc5545(Client().get(path).content.decode())) == 1
    PracticeMember.objects.filter(practice=w.firm, user=w.admin_user).update(
        suspended_at=dt.datetime(2026, 7, 20, tzinfo=dt.UTC)
    )
    assert Client().get(path).status_code == 404
    assert Client().get("/ical/not-a-token.ics").status_code == 404


@freeze_time("2026-07-20 15:00:00")
def test_feed_parses_with_icalendar(w: EngagementWorld) -> None:
    icalendar = pytest.importorskip("icalendar")  # requirements/dev.txt (CI)
    url = _browser(w.sam).post(f"{API}?practice={w.firm.public_id}").json()["url"]
    feed = Client().get(url.split("testserver", 1)[1])
    parsed = icalendar.Calendar.from_ical(feed.content)
    assert [str(c["SUMMARY"]) for c in parsed.walk("VEVENT")] == [
        "Custom — Maple & Pine Supply Co."
    ]


def test_escape_and_fold() -> None:
    assert escape("a;b,c\\d\ne") == "a\\;b\\,c\\\\d\\ne"
    long = "DESCRIPTION:" + "é" * 80
    folded = fold(long)
    assert all(len(part.encode()) <= 75 for part in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == long

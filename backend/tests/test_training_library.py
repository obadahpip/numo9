"""T-03-T15 — training library API: sessions from the generated catalogue, recordings from
configuration (none → not published), watched tick per person (audited), 404 for unknown ids,
signed-in people only; and the catalogue stays in step with docs/training."""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.test import Client, override_settings

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.training import catalogue
from numo9.training.models import TrainingWatch

pytestmark = pytest.mark.django_db

LIST = "/api/v1/training/sessions"


def browser(email: str = "learner@example.test") -> tuple[Client, User]:
    user = User.objects.create_user(email=email, password=None, name="Learner")
    client = Client()
    client.force_login(user)
    return client, user


def test_catalogue_matches_the_training_docs() -> None:
    call_command("training_catalogue", "--check")
    sessions = catalogue.sessions()
    assert [s["id"] for s in sessions] == [f"S{n:02d}" for n in range(1, 11)]
    s04 = catalogue.session("S04")
    assert s04 is not None and s04["core"] == ["accountant", "org_user"]
    assert s04["chapters"][2] == {
        "title": "Sales and the invoice revision 101 → 101-1",
        "start": 14 * 60,
    }
    for role in catalogue.ROLES:  # every role has at least one core session
        assert any(role in s["core"] for s in sessions), role


def test_list_and_detail_without_recordings_show_not_published() -> None:
    client, _ = browser()
    rows = client.get(LIST).json()["sessions"]
    assert len(rows) == 10 and not any(r["published"] or r["watched"] for r in rows)
    detail = client.get(f"{LIST}/S01").json()
    assert detail["recording"] is None and detail["chapters"][0]["start"] == 0
    assert detail["script"] == "training/scripts/s01-platform-owner/"
    assert client.get(f"{LIST}/S99").status_code == 404


@override_settings(
    NUMO9_TRAINING_VIDEOS={
        "S04": {"video": "https://cdn.example.test/s04.mp4", "captions": "https://cdn/s04.vtt"},
        "S05": {"captions": "no video → not published"},
    }
)
def test_configured_recording_is_published() -> None:
    client, _ = browser()
    rows = {r["id"]: r for r in client.get(LIST).json()["sessions"]}
    assert rows["S04"]["published"] and not rows["S05"]["published"]
    recording = client.get(f"{LIST}/S04").json()["recording"]
    assert recording == {
        "video": "https://cdn.example.test/s04.mp4",
        "captions": "https://cdn/s04.vtt",
    }


def test_watched_tick_is_per_person_and_audited() -> None:
    client, user = browser()
    other, _ = browser("other@example.test")
    assert client.put(f"{LIST}/S04/watched").json() == {"watched": True}
    assert client.put(f"{LIST}/S04/watched").status_code == 200  # idempotent
    assert TrainingWatch.objects.filter(user=user).count() == 1
    assert {r["id"] for r in client.get(LIST).json()["sessions"] if r["watched"]} == {"S04"}
    assert not any(r["watched"] for r in other.get(LIST).json()["sessions"])
    assert client.delete(f"{LIST}/S04/watched").json() == {"watched": False}
    assert not TrainingWatch.objects.filter(user=user).exists()
    events = AuditEvent.objects.unscoped(reason="test").filter(object_type="training.Session")
    actions = list(events.values_list("action", flat=True))
    assert sorted(actions) == ["training.session.unwatched", "training.session.watched"]
    assert client.put(f"{LIST}/S99/watched").status_code == 404


def test_anonymous_is_refused() -> None:
    assert Client().get(LIST).status_code in (401, 403)

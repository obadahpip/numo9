"""S-05-T09 — "Operations › Backups & restores": backup jobs report their runs; the console API
shows last backup, PITR window, next scheduled runs, last verification and drill, retention and
a traffic-light status."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.ops import backups
from numo9.ops.models import BackupRun
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db
TOKEN = "backup-" + "r" * 24  # a test placeholder
URL = "/api/v1/platform/ops/backups"
NOW = dt.datetime(2027, 3, 10, 12, 0, tzinfo=dt.UTC)  # a Wednesday


def run(
    kind: str, hours_ago: float, ok: bool = True, minutes: int = 20, **fields: Any
) -> BackupRun:
    finished = NOW - dt.timedelta(hours=hours_ago)
    return BackupRun.objects.create(
        kind=kind,
        succeeded=ok,
        started_at=finished - dt.timedelta(minutes=minutes),
        finished_at=finished,
        **fields,
    )


def healthy() -> None:
    run("full", 24 * 3 + 10, size_bytes=5_000_000_000)  # Sunday
    run("full", 24 * 10 + 10)
    run("diff", 10, size_bytes=200_000_000)
    run("documents", 9)
    run("verify", 7)
    run("drill", 24 * 30, minutes=38, detail="0.00 — all 2 organisations match")


def post(payload: dict[str, Any], token: str = TOKEN) -> Any:
    with override_settings(NUMO9_BACKUP_REPORT_TOKEN=TOKEN):
        return Client().post(
            "/webhooks/backup-report",
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )


def test_jobs_report_runs_with_the_token_only() -> None:
    payload = {
        "kind": "full",
        "succeeded": True,
        "started_at": 1773100000,
        "finished_at": 1773101800,
        "size_bytes": 123,
        "detail": "repo1+repo2",
    }
    assert post(payload, token="other-" + "x").status_code == 404
    assert post(payload).status_code == 201
    saved = BackupRun.objects.get()
    assert (saved.kind, saved.succeeded, saved.duration_seconds, saved.size_bytes) == (
        "full", True, 1800, 123,
    )  # fmt: skip
    assert post({**payload, "kind": "snapshot"}).status_code == 400
    assert post({**payload, "finished_at": 1773000000}).status_code == 400


def test_healthy_status_is_green_with_window_next_runs_and_drill() -> None:
    healthy()
    data = backups.status(NOW)
    assert data["status"] == "green" and data["reasons"] == []
    assert data["last_backup"]["kind"] == "diff"
    assert data["last_full"]["size_bytes"] == 5_000_000_000
    assert data["last_drill"]["duration_seconds"] == 38 * 60
    assert data["pitr_window"]["from"] == NOW - dt.timedelta(hours=24 * 10 + 10)
    assert data["pitr_window"]["to"] == NOW - dt.timedelta(hours=10)
    upcoming = {item["kind"]: item["at"] for item in data["next_runs"]}
    assert upcoming["diff"] == dt.datetime(2027, 3, 11, 2, 15, tzinfo=dt.UTC)  # Thursday
    assert upcoming["full"] == dt.datetime(2027, 3, 14, 2, 15, tzinfo=dt.UTC)  # Sunday
    assert upcoming["verify"] == dt.datetime(2027, 3, 11, 5, 15, tzinfo=dt.UTC)
    assert [r["tier"] for r in data["retention"]] == ["daily", "weekly_full", "monthly", "yearly"]
    assert len(data["recent_runs"]) == 6


@pytest.mark.parametrize(
    ("change", "colour", "reason"),
    [
        (lambda: run("diff", 1, ok=False), "red", "database.failed"),
        (
            lambda: BackupRun.objects.filter(kind="verify").update(
                finished_at=NOW - dt.timedelta(hours=30)
            ),
            "amber",
            "verify.late",
        ),  # fmt: skip
        (
            lambda: BackupRun.objects.filter(kind="documents").update(
                finished_at=NOW - dt.timedelta(hours=50)
            ),
            "red",
            "documents.stale",
        ),  # fmt: skip
        (lambda: BackupRun.objects.filter(kind="drill").delete(), "amber", "drill.never"),
        (
            lambda: BackupRun.objects.filter(kind="drill").update(
                finished_at=NOW - dt.timedelta(days=200)
            ),
            "amber",
            "drill.old",
        ),  # fmt: skip
    ],
)
def test_traffic_light(change: Any, colour: str, reason: str) -> None:
    healthy()
    change()
    data = backups.status(NOW)
    assert data["status"] == colour
    assert reason in data["reasons"]


def test_nothing_recorded_is_red() -> None:
    data = backups.status(NOW)
    assert data["status"] == "red"
    assert {"database.never", "documents.never", "verify.never", "drill.never"} <= set(
        data["reasons"]
    )
    assert data["pitr_window"] == {"from": None, "to": None, "continuous": True}


def test_console_api_for_platform_support_only() -> None:
    healthy()
    response = staff("platform_support").get(URL)
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] in {"green", "amber"}  # times are relative to the real now here
    assert body["last_drill"]["detail"] == "0.00 — all 2 organisations match"
    assert set(body["pitr_window"]) == {"start", "end", "continuous"}
    assert Client().get(URL).status_code in (401, 403, 404)

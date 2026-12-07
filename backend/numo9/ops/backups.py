"""Backups & restores for the console (S-05-T09).

- ``POST /webhooks/backup-report`` (bearer ``NUMO9_BACKUP_REPORT_TOKEN``; 404 otherwise) — the
  backup jobs report each run (infra/backup/pgbackrest/report-backup.sh): ``{"kind", "succeeded",
  "started_at", "finished_at", "size_bytes", "detail"}`` with epoch seconds or ISO times.
- ``status(now)`` — what the page shows: last backup (full or differential), last full, documents,
  verification and restore drill; the point-in-time recovery window; the next scheduled runs
  (docs/operations/backup-policy.md §2); the retention tiers; a traffic-light status with the
  reasons; the last 30 runs.

Traffic light: **red** when the last run of a scheduled kind (database backup, documents,
verification) failed, or none succeeded for 48 hours, or no backup was ever recorded;
**amber** when one is older than 26 hours (the alert threshold) or the last restore drill is
older than 6 months (policy: twice a year) or missing; **green** otherwise.
"""

from __future__ import annotations

import datetime as dt
import hmac
import json
from typing import Any

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import BackupKind, BackupRun

STALE = dt.timedelta(hours=26)
DEAD = dt.timedelta(hours=48)
DRILL_EVERY = dt.timedelta(days=183)
PITR_DAYS = 35
RETENTION = [
    {"tier": "daily", "keep": "35 days"},
    {"tier": "weekly_full", "keep": "5 weeks"},
    {"tier": "monthly", "keep": "13 months"},
    {"tier": "yearly", "keep": "7 years (object lock)"},
]
#: (kind, weekdays 0=Monday, hour, minute) — UTC, as the systemd timers of infra/backup/systemd.
SCHEDULE: tuple[tuple[str, tuple[int, ...], int, int], ...] = (
    ("full", (6,), 2, 15),
    ("diff", (0, 1, 2, 3, 4, 5), 2, 15),
    ("documents", (0, 1, 2, 3, 4, 5, 6), 3, 15),
    ("verify", (0, 1, 2, 3, 4, 5, 6), 5, 15),
)


# ---- report webhook -----------------------------------------------------------------------------


def _when(value: Any) -> dt.datetime | None:
    if isinstance(value, int | float) or (isinstance(value, str) and value.isdigit()):
        return dt.datetime.fromtimestamp(float(value), dt.UTC)
    parsed = parse_datetime(str(value or ""))
    if parsed is not None and parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed


def record_run(payload: dict[str, Any]) -> BackupRun:
    kind = str(payload.get("kind", ""))
    if kind not in BackupKind.values:
        raise ValueError(f"kind must be one of {', '.join(BackupKind.values)}")
    started, finished = _when(payload.get("started_at")), _when(payload.get("finished_at"))
    if started is None or finished is None or finished < started:
        raise ValueError("started_at and finished_at are required, finished_at ≥ started_at")
    return BackupRun.objects.create(
        kind=kind,
        succeeded=bool(payload.get("succeeded")),
        started_at=started,
        finished_at=finished,
        size_bytes=max(0, int(payload.get("size_bytes") or 0)),
        detail=str(payload.get("detail") or "")[:500],
    )


@csrf_exempt
@require_POST
def backup_report_webhook(request: HttpRequest) -> HttpResponse:
    token = str(getattr(settings, "NUMO9_BACKUP_REPORT_TOKEN", "") or "")
    given = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise Http404
    try:
        payload = json.loads(request.body or b"{}")
        if not isinstance(payload, dict):
            raise ValueError("a JSON object is required")
        run = record_run(payload)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    return JsonResponse({"id": run.pk}, status=201)


# ---- status -------------------------------------------------------------------------------------


def run_dict(run: BackupRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "kind": run.kind,
        "succeeded": run.succeeded,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "duration_seconds": run.duration_seconds,
        "size_bytes": run.size_bytes,
        "detail": run.detail,
    }


def next_runs(now: dt.datetime) -> list[dict[str, Any]]:
    now = now.astimezone(dt.UTC)
    upcoming = []
    for kind, weekdays, hour, minute in SCHEDULE:
        for days in range(8):
            day = (now + dt.timedelta(days=days)).date()
            at = dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt.UTC)
            if day.weekday() in weekdays and at > now:
                upcoming.append({"kind": kind, "at": at})
                break
    return sorted(upcoming, key=lambda item: item["at"])


def _last(kinds: tuple[str, ...], succeeded: bool | None = None) -> BackupRun | None:
    runs = BackupRun.objects.filter(kind__in=kinds)
    if succeeded is not None:
        runs = runs.filter(succeeded=succeeded)
    return runs.order_by("-finished_at").first()


def status(now: dt.datetime | None = None) -> dict[str, Any]:
    now = now or timezone.now()
    database = ("full", "diff")
    last_backup = _last(database, succeeded=True)
    last_full = _last(("full",), succeeded=True)
    reasons: list[str] = []
    level = 0  # 0 green, 1 amber, 2 red

    def flag(new_level: int, reason: str) -> None:
        nonlocal level
        level = max(level, new_level)
        reasons.append(reason)

    for label, kinds in (
        ("database", database),
        ("documents", ("documents",)),
        ("verify", ("verify",)),
    ):
        latest = _last(kinds)
        good = _last(kinds, succeeded=True)
        if latest is None:
            flag(2, f"{label}.never")
        elif not latest.succeeded:
            flag(2, f"{label}.failed")
        elif good is not None and now - good.finished_at > DEAD:
            flag(2, f"{label}.stale")
        elif good is not None and now - good.finished_at > STALE:
            flag(1, f"{label}.late")
    drill = _last(("drill",))
    if drill is None:
        flag(1, "drill.never")
    elif not drill.succeeded:
        flag(1, "drill.failed")
    elif now - drill.finished_at > DRILL_EVERY:
        flag(1, "drill.old")

    fulls = BackupRun.objects.filter(
        kind="full", succeeded=True, finished_at__gte=now - dt.timedelta(days=PITR_DAYS)
    ).order_by("started_at")
    oldest_full = fulls.first()
    return {
        "generated_at": now,
        "status": ("green", "amber", "red")[level],
        "reasons": reasons,
        "last_backup": run_dict(last_backup),
        "last_full": run_dict(last_full),
        "last_documents": run_dict(_last(("documents",))),
        "last_verify": run_dict(_last(("verify",))),
        "last_drill": run_dict(drill),
        "pitr_window": {
            "from": oldest_full.finished_at if oldest_full else None,
            "to": last_backup.finished_at if last_backup else None,
            "continuous": True,  # WAL archiving between backups (alert NUMO9WalArchiveStale)
        },
        "next_runs": next_runs(now),
        "retention": RETENTION,
        "recent_runs": [run_dict(run) for run in BackupRun.objects.order_by("-finished_at")[:30]],
    }

"""GitHub issues webhook → support request status (T-05H-T06).

``POST /webhooks/github`` — the repository's webhook (content type JSON, events *Issues*), signed
with ``NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET``: ``X-Hub-Signature-256: sha256=<HMAC-SHA256 of the
body>``, compared in constant time. No secret configured → ``404``; a missing or wrong signature
→ ``401`` and nothing is read.

For an ``issues`` event the request linked to the issue number is brought in line with the issue
(``apply_issue``):

- **status** — closed issue → *Closed*; else the ``status/*`` label (*Fix released* > *In
  progress* > *Acknowledged*); none → *Received*;
- **severity**, **kind**, **module** — from the ``sev-*``, kind and ``module/*`` labels when set
  (triage changes them on GitHub);
- the first time a request leaves *Received* it is **acknowledged** (the SLA clock stops),
  the first time it is *Fix released* or *Closed* it is **resolved**; *Closed* sets
  ``closed_at`` (reopening clears it).

An issue opened on GitHub (an issue form, not the app) gets its own request (source ``github``)
so the console queue mirrors the board; its severity comes from the ``sev-*`` label or the form's
*Severity* answer (default Sev-3), its module from the form. ``ping`` answers 200. Every change is
audited (``support.request.synced``). Replays are harmless: the state is recomputed, not stepped.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import labels
from .models import Kind, Severity, Source, Status, SupportRequest, SyncState
from .redaction import scrub_request_text

STATUS_ORDER = (Status.FIX_RELEASED, Status.IN_PROGRESS, Status.ACKNOWLEDGED)
_FORM_FIELD = re.compile(r"^###\s+(?P<label>[^\n]+)\n+(?P<value>[^\n#][^\n]*)", re.MULTILINE)
_SEVERITY_TEXT = re.compile(r"\bSev-([1-4])\b", re.IGNORECASE)
_OWN_ISSUE = re.compile(r"\| Numo9 request \| #(\d+) \(")


def signature_ok(body: bytes, header: str, secret: str) -> bool:
    if not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def _label_names(issue: dict[str, Any]) -> set[str]:
    return {str(label.get("name", "")) for label in issue.get("labels") or [] if label}


def status_of(issue: dict[str, Any]) -> str:
    if issue.get("state") == "closed":
        return Status.CLOSED
    found = {labels.STATUS[name] for name in _label_names(issue) if name in labels.STATUS}
    return next((status for status in STATUS_ORDER if status in found), Status.RECEIVED)


def _form_answers(body: str) -> dict[str, str]:
    return {m["label"].strip().lower(): m["value"].strip() for m in _FORM_FIELD.finditer(body)}


def _when(issue: dict[str, Any], key: str) -> Any:
    value = issue.get(key)
    parsed = parse_datetime(value) if isinstance(value, str) else None
    return parsed or timezone.now()


def _from_labels(item: SupportRequest, names: set[str]) -> None:
    severity = sorted(name for name in names if name in labels.SEVERITY)
    if severity:
        item.severity = severity[0]  # the most severe when two are set
    kinds = {kind: label for kind, label in labels.KIND.items() if label in names}
    if kinds:
        item.kind = next(iter(kinds))
    modules = sorted(n.removeprefix(labels.MODULE_PREFIX) for n in names if n.startswith("module/"))
    if modules:
        item.module = modules[0][:40]


def _new_from_github(issue: dict[str, Any]) -> SupportRequest:
    body = str(issue.get("body") or "")
    answers = _form_answers(body)
    names = _label_names(issue)
    severity: str = Severity.SEV_3
    match = _SEVERITY_TEXT.search(answers.get("severity", ""))
    if match:
        severity = f"sev-{match.group(1)}"
    kind = Kind.REQUEST if "type/request" in names else Kind.DEFECT
    item = SupportRequest(
        source=Source.GITHUB,
        kind=kind,
        severity=severity,
        module=answers.get("module", "").lower().replace(" ", "-")[:40]
        if answers.get("module", "").lower() not in ("", "not sure", "_no response_")
        else "",
        title=scrub_request_text(str(issue.get("title") or ""))[:200],
        description=scrub_request_text(body)[:10_000],
        context={"organisation": scrub_request_text(answers.get("organisation", ""))[:200]},
        reported_at=_when(issue, "created_at"),
        github_number=int(issue["number"]),
        github_url=str(issue.get("html_url") or "")[:300],
        sync_state=SyncState.SYNCED,
    )
    _from_labels(item, names)
    return item


def apply_issue(issue: dict[str, Any], action: str = "") -> SupportRequest | None:
    """Bring the request of ``issue`` in line with it (see the module docstring)."""
    from numo9.audit.service import record

    number = int(issue["number"])
    with transaction.atomic():
        item = SupportRequest.objects.select_for_update().filter(github_number=number).first()
        if item is None:
            own = _OWN_ISSUE.search(str(issue.get("body") or ""))
            if own:  # our issue, before push() stored its number (a race): link it
                item = (
                    SupportRequest.objects.select_for_update()
                    .filter(pk=int(own.group(1)), github_number__isnull=True)
                    .first()
                )
                if item is not None:
                    item.github_number = number
                    item.github_url = str(issue.get("html_url") or "")[:300]
                    item.sync_state = SyncState.SYNCED
        created = False
        if item is None:
            if action not in ("opened", "labeled", "edited", "reopened", "closed"):
                return None
            item = _new_from_github(issue)
            created = True
        before = {f: getattr(item, f) for f in ("status", "severity", "kind", "module")}
        _from_labels(item, _label_names(issue))
        status = status_of(issue)
        item.status = status
        now = timezone.now()
        if status != Status.RECEIVED and item.acknowledged_at is None:
            item.acknowledged_at = now
        if status in (Status.FIX_RELEASED, Status.CLOSED) and item.resolved_at is None:
            item.resolved_at = now
        if status == Status.CLOSED:
            item.closed_at = item.closed_at or _when(issue, "closed_at")
        else:
            item.closed_at = None
        item.save()
        changes = {
            field: [old, getattr(item, field)]
            for field, old in before.items()
            if old != getattr(item, field)
        }
        if item.kind == Kind.WARRANTY_ADJUSTMENT:
            from .warranty import from_request

            from_request(item)  # the register entry (T-05H-T35), once
        if created or changes:
            record(
                "support.request.synced",
                obj=item,
                organisation=None,
                changes=None if created else changes,
                meta={"issue": number, "action": action, "created": created},
            )
    return item


@csrf_exempt
@require_POST
def github_webhook(request: HttpRequest) -> HttpResponse:
    secret = getattr(settings, "NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET", "")
    if not secret:
        return HttpResponse(status=404)
    body = request.body
    if not signature_ok(body, request.headers.get("X-Hub-Signature-256", ""), secret):
        return JsonResponse({"code": "webhook.signature_invalid"}, status=401)
    event = request.headers.get("X-GitHub-Event", "")
    if event == "ping":
        return JsonResponse({"ok": True})
    if event != "issues":
        return JsonResponse({"ignored": event})
    try:
        payload = json.loads(body)
        issue = payload["issue"]
        int(issue["number"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"code": "webhook.payload_invalid"}, status=400)
    if issue.get("pull_request"):
        return JsonResponse({"ignored": "pull_request"})
    item = apply_issue(issue, str(payload.get("action", "")))
    return JsonResponse(
        {"request": item.pk if item else None, "status": item.status if item else None}
    )

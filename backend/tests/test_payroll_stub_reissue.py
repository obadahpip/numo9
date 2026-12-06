"""N-05-T10 — re-issue a stub after a correction, with a version stamp.

Acceptance: v2 shown, v1 retained (integration through the API and the generation job). Also: v2
is assembled from the figures as they stand now (a correction run posted for the employee changes
the year to date), its PDF says "version 2" and "Re-issued — replaces version 1. Reason: …", v1's
PDF stays downloadable and unchanged, the audit event, and the refusals (no reason, not the
current version, a re-issue still being made, permission).
"""

from __future__ import annotations

import datetime as dt
import io
import re
from decimal import Decimal
from typing import Any

import pdfplumber
import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.files.storage import open_object
from numo9.payroll import stubs as service
from numo9.payroll.models import PayStub
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import MAYA, E, S, add_line, new_run, posted, stub_org
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
DEC_11 = dt.date(2026, 12, 11)


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def pdf_text(key: str) -> str:
    with pdfplumber.open(io.BytesIO(open_object(key).read())) as doc:
        return re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in doc.pages))


@pytest.fixture
def ctx(s3: str) -> dict[str, Any]:
    org = stub_org()
    team = payroll_team(org)
    maya = worker(org, status="active")
    pay_run = new_run(org, DEC_11, run_type="correction")
    add_line(pay_run, maya, MAYA)
    pay_run = posted(pay_run, team)
    service.dispatch(service.prepare(pay_run, team["dana"]))
    with org_context(org):
        v1 = PayStub.objects.get(run=pay_run)
    base = f"/api/v1/o/{org.public_id}/payroll"
    return {"org": org, "team": team, "run": pay_run, "maya": maya, "v1": v1, "base": base, **team}


def test_reissue_shows_v2_and_keeps_v1(ctx: dict[str, Any], sent: list[Any]) -> None:
    org, team, v1 = ctx["org"], ctx["team"], ctx["v1"]
    v1_pdf = open_object(v1.file_key).read()
    # the correction: an overtime correction run for Maya, paid the same day, posted
    fix = new_run(org, DEC_11, run_type="correction")
    add_line(fix, ctx["maya"], [(E, "overtime", "200.00"), (S, "federal_tax", "40.00")])
    fix = posted(fix, team)
    client = browser(ctx["omar"])
    answer = client.post(
        f"{ctx['base']}/stubs/{v1.public_id}/reissue",
        {"reason": "Overtime added by correction run", "source_run": str(fix.public_id)},
        "application/json",
    )
    assert answer.status_code == 202, answer.content
    body = answer.json()
    assert (body["version"], body["status"], body["is_current"]) == (2, "pending", False)
    with org_context(org):
        v2 = PayStub.objects.get(public_id=body["id"])
        batch = v2.batch
    assert batch is not None and batch.kind == "reissue" and batch.job is not None
    service.dispatch(batch)  # what the job does
    v1.refresh_from_db()
    v2.refresh_from_db()
    assert (v1.version, v1.is_current, v1.status) == (1, False, "ready")
    assert (v2.version, v2.is_current, v2.status) == (2, True, "ready")
    assert v2.replaces == v1 and v2.source_run == fix and v2.created_by == ctx["omar"]
    assert v2.reason == "Overtime added by correction run"
    # v2: the figures as they stand now — the correction run is in the year to date
    earnings = next(s for s in v2.data["sections"] if s["key"] == "earnings")
    overtime = next(r for r in earnings["rows"] if r["code"] == "overtime")
    assert (overtime["current"], overtime["ytd"]) == ("0.00", "200.00")
    assert v2.data["totals"]["net"] == v1.data["totals"]["net"] == "1892.57"
    text = pdf_text(v2.file_key)
    assert "version 2" in text
    assert "Re-issued — replaces version 1. Reason: Overtime added by correction run" in text
    # v1 retained: same file, still downloadable
    assert open_object(v1.file_key).read() == v1_pdf and "version 1" in pdf_text(v1.file_key)
    old = client.get(f"{ctx['base']}/stubs/{v1.public_id}/pdf").json()
    assert old["name"].endswith("-v1.pdf")
    # shown: the run's list has v2, the detail lists both versions
    listing = client.get(f"{ctx['base']}/runs/{ctx['run'].public_id}/stubs").json()
    assert [(s["id"], s["version"], s["versions"]) for s in listing["stubs"]] == [
        (str(v2.public_id), 2, 2)
    ]
    detail = client.get(f"{ctx['base']}/stubs/{v2.public_id}").json()
    assert [(h["version"], h["is_current"]) for h in detail["history"]] == [(2, True), (1, False)]
    with org_context(org):
        current = list(service.current_stubs(ctx["maya"]))
        event = AuditEvent.objects.get(action="payroll.payrun.stubs_reissued")
    assert v2 in current and v1 not in current
    assert event.meta["ready"] == 1


def test_refusals(ctx: dict[str, Any]) -> None:
    client = browser(ctx["omar"])
    url = f"{ctx['base']}/stubs/{ctx['v1'].public_id}/reissue"
    short = client.post(url, {"reason": "typo"}, "application/json")
    assert short.status_code == 409 and short.json()["code"] == "payroll.stubs.reason_required"
    first = service.reissue(ctx["v1"], ctx["omar"], "Address corrected on file")
    pending = client.post(url, {"reason": "Another correction here"}, "application/json")
    assert pending.json()["code"] == "payroll.stubs.reissue_pending"
    assert first.batch is not None
    service.dispatch(first.batch)
    old = client.post(url, {"reason": "Another correction here"}, "application/json")
    assert old.json()["code"] == "payroll.stubs.not_current"
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    hr = User.objects.create_user("hr@mapleandpine.ca", name="Hana")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    assert (
        browser(hr).post(url, {"reason": "Not allowed to"}, "application/json").status_code == 403
    )
    assert Decimal(first.net) == Decimal("1892.57")

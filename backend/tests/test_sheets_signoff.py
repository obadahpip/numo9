"""L-03-T05 — sign-off: prepared, then reviewed by someone else.

Acceptance: self-review is refused (service, API 409 and the database check). Also: review needs
preparation, no double sign-off, each sign-off stores a version, any later change (a cell, a tab)
clears both sign-offs (audited), the workbook body carries the chips' data.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client
from django.utils import timezone

from numo9.sheets.models import SheetVersion, Workbook
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_helpers import first_sheet, workbook

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    book = workbook(org, "Lead schedule — Dec 2026")
    clients = {}
    for key in ("owner", "adviser"):
        clients[key] = Client()
        clients[key].force_login(who[key])
    base = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}"
    return {"org": org, "book": book, "clients": clients, "base": base, **who}


def sign(ctx: dict[str, Any], who: str, role: str) -> Any:
    return ctx["clients"][who].post(
        f"{ctx['base']}/signoff", {"role": role}, content_type="application/json"
    )


def test_prepare_then_review_by_someone_else(ctx: dict[str, Any]) -> None:
    early = sign(ctx, "adviser", "reviewed")
    assert early.status_code == 409 and early.json()["code"] == "sheets.signoff.not_prepared"
    prepared = sign(ctx, "owner", "prepared")
    assert prepared.status_code == 200, prepared.content
    chips = prepared.json()["signoffs"]
    assert chips["prepared"]["by"] == "Dana Lee" and chips["reviewed"] is None
    again = sign(ctx, "adviser", "prepared")
    assert again.status_code == 409 and again.json()["code"] == "sheets.signoff.already"

    self_review = sign(ctx, "owner", "reviewed")
    assert self_review.status_code == 409
    assert self_review.json() == {
        "code": "sheets.signoff.self_review",
        "detail": "You prepared this sheet: someone else has to review it.",
    }
    reviewed = sign(ctx, "adviser", "reviewed")
    assert reviewed.status_code == 200
    assert reviewed.json()["signoffs"]["reviewed"]["by"] == "Sam Patel"
    with org_context(ctx["org"]):
        versions = list(
            SheetVersion.objects.filter(workbook=ctx["book"]).values_list("number", "reason")
        )
    assert sorted(versions) == [(1, "prepared"), (2, "reviewed")]


def test_the_database_refuses_self_review_too(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]), pytest.raises(IntegrityError), transaction.atomic():
        now = timezone.now()
        Workbook._base_manager.filter(pk=ctx["book"].pk).update(
            prepared_by=ctx["owner"], prepared_at=now, reviewed_by=ctx["owner"], reviewed_at=now
        )


def test_a_change_after_sign_off_clears_it(ctx: dict[str, Any]) -> None:
    sign(ctx, "owner", "prepared")
    sign(ctx, "adviser", "reviewed")
    sheet = first_sheet(ctx["book"])
    patched = ctx["clients"]["owner"].post(
        f"{ctx['base']}/tabs/{sheet.public_id}/patch",
        {"base_version": 0, "changes": [{"cell": "B7", "set": 12}]},
        content_type="application/json",
    )
    assert patched.json()["signoffs_cleared"] is True
    body = ctx["clients"]["owner"].get(ctx["base"]).json()
    assert body["signoffs"] == {"prepared": None, "reviewed": None}
    nothing = ctx["clients"]["owner"].post(
        f"{ctx['base']}/tabs/{sheet.public_id}/patch",
        {"base_version": 1, "changes": [{"cell": "B8", "set": 1}]},
        content_type="application/json",
    )
    assert nothing.json()["signoffs_cleared"] is False
    # a tab change clears them as well
    sign(ctx, "owner", "prepared")
    added = ctx["clients"]["owner"].post(
        f"{ctx['base']}/tabs", {"name": "Notes"}, content_type="application/json"
    )
    assert added.status_code == 201
    assert ctx["clients"]["owner"].get(ctx["base"]).json()["signoffs"]["prepared"] is None
    from numo9.audit.models import AuditEvent

    with org_context(ctx["org"]):
        events = AuditEvent.objects.filter(object_type="sheets.Workbook").values_list(
            "changes", flat=True
        )
        signed = [c for c in events if "prepared_at" in c]
    assert len(signed) >= 4  # prepared, cleared, prepared, cleared — the workbook's history

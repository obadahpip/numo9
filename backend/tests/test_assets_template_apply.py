"""I-04-T07: "Apply to existing assets" — the preview lists the affected assets and nothing
changes until confirmed; confirming runs one A-08 job that changes each asset with its own audit
event."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.models import AssetType, FixedAsset
from numo9.assets.tasks import template_apply_job
from numo9.assets.template_apply import APPLY_JOB, apply_preview, start_apply
from numo9.assets.templates import TemplateRefused
from numo9.audit.models import AuditEvent
from numo9.jobs.models import JobRun, JobStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Practice, PracticeAssignment

from .asset_helpers import org_with_chart
from .depreciation_helpers import registered_asset
from .job_helpers import deliver
from .purchase_helpers import member
from .template_helpers import version

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    org = org_with_chart()
    kinds = {k.template_key: k for k in AssetType._base_manager.filter(organisation=org)}
    desk = registered_asset(org, kinds["furniture"], name="Desk")  # SL 84 months
    chair = registered_asset(org, kinds["furniture"], name="Chair", number="FA-0100")
    same = registered_asset(
        org,
        kinds["furniture"],
        name="Shelving",
        number="FA-0200",
        book_method="db",
        book_rate=D("20"),
        useful_life_months=None,
    )
    van = registered_asset(org, kinds["vehicles"], name="Van", number="FA-0300")
    return {"org": org, "desk": desk, "chair": chair, "same": same, "van": van}


def test_preview_lists_affected_assets_and_changes_nothing(books: dict[str, Any]) -> None:
    published = version(books["org"], published=True)
    lines = apply_preview(published, books["org"])
    assert [line.number for line in lines] == [books["desk"].number, "FA-0100"]
    first = lines[0].as_json()
    assert first["before"] == {
        "book_method": "sl",
        "book_rate": None,
        "useful_life_months": 84,
        "convention": "full_month",
    }
    assert first["after"] == {
        "book_method": "db",
        "book_rate": "20.00",
        "useful_life_months": None,
        "convention": "full_month",
    }
    assert first["changed"] == ["book_method", "book_rate", "useful_life_months"]
    books["desk"].refresh_from_db()
    assert books["desk"].book_method == "sl"  # nothing changed


def test_confirm_runs_one_job_with_an_audit_event_per_asset(
    books: dict[str, Any], sent: list[dict[str, Any]]
) -> None:
    org = books["org"]
    owner = member(org, "owner@maple.ca", "owner")
    published = version(org, published=True)
    ids = [line.asset_public_id for line in apply_preview(published, org)]
    run = start_apply(published, org, ids, user=owner)
    assert run.task_name == APPLY_JOB and run.status == JobStatus.QUEUED
    again = start_apply(published, org, list(reversed(ids)), user=owner)
    assert again.pk == run.pk  # the same confirmation starts once
    assert len(sent) == 1
    books["desk"].refresh_from_db()
    assert books["desk"].book_method == "sl"  # still nothing until the job runs
    result = deliver(template_apply_job, sent[0])
    assert result["changed"] == 2 and result["failed"] == 0
    for name in ("desk", "chair"):
        books[name].refresh_from_db()
        assert (books[name].book_method, books[name].book_rate) == ("db", D("20.00"))
        assert books[name].useful_life_months is None
    books["van"].refresh_from_db()
    assert books["van"].book_method == "sl"  # not a category of the template
    with org_context(org):
        events = AuditEvent.objects.filter(
            action="assets.fixedasset.updated",
            object_id__in=[str(books["desk"].public_id), str(books["chair"].public_id)],
        )
        assert events.count() == 2
        assert {tuple(sorted(e.changes)) for e in events} == {
            ("book_method", "book_rate", "useful_life_months")
        }
        first = events.first()
        assert first is not None
        batch = AuditEvent.objects.get(action="audit.batch", batch_id=first.batch_id)
        assert batch.meta["template_version"] == str(published.public_id)
    run.refresh_from_db()
    assert JobRun._base_manager.get(pk=run.pk).status == JobStatus.SUCCEEDED
    assert apply_preview(published, org) == []


def test_only_published_applicable_versions_with_something_to_change(
    books: dict[str, Any], sent: list[dict[str, Any]]
) -> None:
    org = books["org"]
    draft = version(org)
    with pytest.raises(TemplateRefused) as caught:
        apply_preview(draft, org)
    assert caught.value.code == "assets.templates.not_published"
    stranger = Practice.objects.create(name="Unassigned CPA")
    theirs = version(stranger, published=True)
    with pytest.raises(TemplateRefused) as foreign:
        apply_preview(theirs, org)
    assert foreign.value.code == "assets.templates.not_applicable"
    PracticeAssignment.objects.create(practice=stranger, organisation=org)
    assert len(apply_preview(theirs, org)) == 2  # once it serves the organisation
    published = version(org, 2027, published=True)
    with pytest.raises(TemplateRefused) as nothing:
        start_apply(published, org, [str(books["same"].public_id)])
    assert nothing.value.code == "assets.templates.nothing_to_apply"
    assert sent == []


def test_asset_changed_after_preview_is_left_unchanged(
    books: dict[str, Any], sent: list[dict[str, Any]]
) -> None:
    org = books["org"]
    published = version(org, published=True)
    ids = [line.asset_public_id for line in apply_preview(published, org)]
    start_apply(published, org, ids)
    with org_context(org):
        chair = FixedAsset.objects.get(pk=books["chair"].pk)
        chair.book_method, chair.book_rate, chair.useful_life_months = "db", D("20"), None
        chair.save()
    result = deliver(template_apply_job, sent[0])
    assert (result["changed"], result["unchanged"]) == (1, 1)

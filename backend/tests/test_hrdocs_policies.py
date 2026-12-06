"""M-05-T07 — ``Policy`` + ``PolicyVersion``; publishing asks for acknowledgements (M-04-T08)
and notifies the employees (A-07).

Acceptance: a new version resets the acknowledgements. Also: a policy starts with draft v1;
publishing asks every active / on-leave employee it applies to (not contractors, drafts or
terminated workers; a department policy only that department's employees) and notifies their
users once the transaction commits; percent = acknowledged ÷ audience; publishing v2 retires
v1, supersedes v1's unanswered requests (they can't be acknowledged any more) and keeps v1's
acknowledgements in the history; the draft of v2 starts from v1's text; one draft at a time;
published versions never change; refusal codes; scoping.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.accounts.models import User
from numo9.hrdocs import acknowledgements as acks
from numo9.hrdocs import policies
from numo9.hrdocs.models import Acknowledgement, Policy, PolicyVersion
from numo9.notifications.models import Notification
from numo9.people import lifecycle
from numo9.people.models import WorkerAssignment
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.people_helpers import department, link_matching, position, worker

pytestmark = pytest.mark.django_db
D = dt.date


def member(org: Organisation, email: str, name: str, role: str = "employee") -> User:
    user = User.objects.create_user(email=email, password="x" * 12, name=name)
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


@pytest.fixture
def team() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    t: dict[str, Any] = {"org": org, "dana": member(org, "dana@mapleandpine.ca", "Dana Lee", "hr")}
    for key, first, last in (
        ("maya", "Maya", "Chen"),
        ("luc", "Luc", "Tremblay"),
        ("priya", "Priya", "Nair"),
    ):
        email = f"{first.lower()}@mapleandpine.ca"
        t[f"u_{key}"] = member(org, email, f"{first} {last}")
        w = worker(org, legal_first_name=first, legal_last_name=last, email=email)
        with org_context(org):
            lifecycle.activate(w)
        link_matching(org, [w], [t[f"u_{key}"]])  # self-service link (M-06)
        t[key] = w
    t["contractor"] = worker(org, legal_first_name="Ravi", email="ravi@ex.ca", type="contractor")
    t["draft"] = worker(org, legal_first_name="Sofia", email="sofia@ex.ca")  # not hired yet
    with org_context(org):
        lifecycle.activate(t["contractor"])
    return t


def inbox(user: User) -> list[Notification]:
    return list(Notification.objects.filter(recipient=user).order_by("id"))


def test_new_version_resets_acknowledgements(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    org, dana = team["org"], team["dana"]
    with org_context(org):
        policy = policies.create_policy(
            org, "Workplace harassment and violence", dana, body="We do not tolerate harassment."
        )
        v1 = policy.draft
        assert v1 is not None and v1.version == 1 and policy.current_version is None
        assert policies.summary(policy).audience == 3  # Maya, Luc, Priya
        with django_capture_on_commit_callbacks(execute=True):
            policies.publish(v1, dana)
        v1.refresh_from_db()
        assert v1.status == "published" and v1.published_by == dana
        asked = acks.acknowledgements_of(v1)
        assert sorted(a.worker.legal_first_name for a in asked) == ["Luc", "Maya", "Priya"]
        assert {a.status for a in asked} == {"pending"}
        [note] = inbox(team["u_maya"])
        assert note.title_key == "notifications.hrdocs.policy_published"
        assert note.body_params["policy"] == "Workplace harassment and violence"
        assert note.body_params["version"] == 1
        assert inbox(dana) == []

        acks.acknowledge(team["maya"], v1, team["u_maya"], ip="203.0.113.7")
        acks.acknowledge(team["luc"], v1, team["u_luc"], ip="203.0.113.8")
        first = policies.summary(policy)
        assert (first.acknowledged, first.audience, first.percent, first.outstanding) == (
            2,
            3,
            67,
            1,
        )

        v2 = policies.draft_version(policy, dana)
        assert (v2.version, v2.body, v2.status) == (2, "We do not tolerate harassment.", "draft")
        assert policies.draft_version(policy, dana).pk == v2.pk  # one draft at a time
        v2.body = "We do not tolerate harassment or violence. Report it to HR."
        v2.change_note = "Violence added; reporting line."
        v2.save()
        with django_capture_on_commit_callbacks(execute=True):
            policies.publish(v2, dana)
        v1.refresh_from_db()
        assert v1.status == "retired" and policy.current_version == v2
        reset = policies.summary(policy)
        assert (reset.version, reset.acknowledged, reset.audience, reset.percent) == (v2, 0, 3, 0)
        # History kept: what v1 got stays; Priya's unanswered v1 request is superseded.
        old = {a.worker.legal_first_name: a.status for a in acks.acknowledgements_of(v1)}
        assert old == {"Maya": "acknowledged", "Luc": "acknowledged", "Priya": "superseded"}
        with pytest.raises(ValidationError) as late:
            acks.acknowledge(team["priya"], v1, team["u_priya"])
        assert codes(late.value) == {"document": ["hrdocs.ack.superseded"]}
        assert len(inbox(team["u_priya"])) == 2
        acks.acknowledge(team["priya"], v2, team["u_priya"])
        assert policies.summary(policy).percent == 33
        assert Acknowledgement.objects.filter(worker=team["maya"]).count() == 2


def test_department_policy_and_full_acknowledgement(team: dict[str, Any]) -> None:
    org, dana = team["org"], team["dana"]
    warehouse = department(org, "WH", "Warehouse")
    office = department(org, "OF", "Office")
    with org_context(org):
        for key, dept in (("maya", warehouse), ("luc", office), ("priya", warehouse)):
            WorkerAssignment.objects.create(
                organisation=org,
                worker=team[key],
                position=position(org, f"Role {key}", dept),
                effective_from=D(2026, 1, 5),
            )
        with pytest.raises(ValidationError) as none:
            policies.create_policy(org, "Forklift safety", dana, audience="departments", body="x")
        assert codes(none.value) == {"departments": ["hrdocs.policy.departments"]}
        policy = policies.create_policy(
            org,
            "Forklift safety",
            dana,
            audience="departments",
            departments=[warehouse],
            body="Only certified operators drive forklifts.",
        )
        assert [w.legal_first_name for w in policies.audience(policy, D(2026, 6, 1))] == [
            "Maya",
            "Priya",
        ]
        version = policies.publish(policy.versions.get(), dana, day=D(2026, 6, 1))
        assert acks.acknowledgements_of(version).count() == 2
        for key in ("maya", "priya"):
            acks.acknowledge(team[key], version, team[f"u_{key}"])
        assert policies.summary(policy, D(2026, 6, 1)).percent == 100


def test_rules(team: dict[str, Any]) -> None:
    org, dana = team["org"], team["dana"]
    with org_context(org):
        policy = policies.create_policy(org, "Remote work", dana)
        with pytest.raises(ValidationError) as empty:
            policies.publish(policy.versions.get(), dana)
        assert codes(empty.value) == {"body": ["hrdocs.policy.empty"]}
        version = policy.versions.get()
        version.body = "Up to two days a week."
        version.save()
        with pytest.raises(ValidationError) as anonymous:
            policies.publish(version, None)
        assert codes(anonymous.value) == {"published_by": ["hrdocs.policy.user"]}
        policies.publish(version, dana)
        with pytest.raises(ValidationError) as twice:
            policies.publish(version, dana)
        assert codes(twice.value) == {"status": ["hrdocs.policy.not_draft"]}
        version.refresh_from_db()
        version.body = "Changed after publication."
        with pytest.raises(ValidationError) as locked:
            version.save()
        assert codes(locked.value) == {"body": ["hrdocs.policy.version_locked"]}
        with pytest.raises(ValidationError) as taken:
            policies.create_policy(org, "  remote   WORK ", dana)
        assert codes(taken.value) == {"title": ["hrdocs.policy.title_taken"]}
        with pytest.raises(ValidationError) as untitled:
            policies.create_policy(org, "  ", dana)
        assert codes(untitled.value) == {"title": ["hrdocs.policy.title"]}
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not Policy.objects.exists() and not PolicyVersion.objects.exists()

"""M-05-T09 — policy library API (the screen's endpoints): acknowledgement % and reminders.

Acceptance (with the Vitest of the screen): the % is accurate. Here: the list shows
acknowledged / employees the policy applies to and the percent after each acknowledgement and
after a new version (reset); the detail lists the versions with their acknowledgements and who
hasn't acknowledged; Remind sends one notification per outstanding employee (someone hired after
the publication is asked then), skips those reminded in the last 12 hours, and needs a published
version; drafts are edited and published through the API; validation errors are 400s;
permissions per role (Payroll reads, Employee nothing); 402 without Payroll.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.hrdocs import acknowledgements as acks
from numo9.hrdocs.models import Acknowledgement, PolicyVersion
from numo9.notifications.models import Notification
from numo9.people import lifecycle
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.hrdocs_helpers import employer
from tests.journal_helpers import people
from tests.people_helpers import link_matching, worker

pytestmark = pytest.mark.django_db


def post(c: Client, url: str, body: Any = None) -> Any:
    return c.post(url, body or {}, content_type="application/json")


def patch(c: Client, url: str, body: Any) -> Any:
    return c.patch(url, body, content_type="application/json")


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    owner = people(org)["owner"]
    out: dict[str, Any] = {"org": org, "owner": owner}
    for first, last in (("Maya", "Chen"), ("Luc", "Tremblay"), ("Priya", "Nair")):
        email = f"{first.lower()}@mapleandpine.ca"
        user = User.objects.create_user(email, name=f"{first} {last}")
        OrganisationMember.objects.create(organisation=org, user=user, role="employee")
        w = worker(org, legal_first_name=first, legal_last_name=last, email=email)
        with org_context(org):
            lifecycle.activate(w)
        link_matching(org, [w], [user])  # self-service link (M-06)
        out[first.lower()], out[f"u_{first.lower()}"] = w, user
    client = Client()
    client.force_login(owner)
    out.update(client=client, base=f"/api/v1/o/{org.public_id}/hr-documents")
    return out


def row_of(c: Client, base: str, title: str) -> dict[str, Any]:
    return next(r for r in c.get(f"{base}/policies").json()["results"] if r["title"] == title)


def test_percent_is_accurate_and_resets_on_a_new_version(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    made = post(c, f"{base}/policies", {"title": "Health and safety", "body": "Wear boots."})
    assert made.status_code == 201, made.json()
    policy = made.json()
    assert policy["draft"]["version"] == 1 and policy["current"] is None
    assert (policy["acknowledged"], policy["audience_size"], policy["percent"]) == (0, 3, 0)
    with django_capture_on_commit_callbacks(execute=True):
        published = post(c, f"{base}/policy-versions/{policy['draft']['id']}/publish")
    assert published.status_code == 200
    body = published.json()
    assert body["current"]["version"] == 1 and body["current"]["published_by"] == "Dana Lee"
    assert body["draft"] is None and len(body["not_acknowledged"]) == 3
    with org_context(org):
        version = PolicyVersion.objects.get(public_id=body["current"]["id"])

    expected = [(1, 33), (2, 67), (3, 100)]
    with org_context(org):
        for key, (count, percent) in zip(("maya", "luc", "priya"), expected, strict=True):
            acks.acknowledge(ctx[key], version, ctx[f"u_{key}"])
            row = row_of(c, base, "Health and safety")
            assert (row["acknowledged"], row["audience_size"], row["percent"]) == (
                count,
                3,
                percent,
            )
    detail = c.get(f"{base}/policies/{policy['id']}").json()
    assert detail["not_acknowledged"] == [] and detail["outstanding"] == 0

    draft = post(c, f"{base}/policies/{policy['id']}/versions")
    assert draft.status_code == 201 and draft.json()["version"] == 2
    assert draft.json()["body"] == "Wear boots."
    edited = patch(
        c,
        f"{base}/policy-versions/{draft.json()['id']}",
        {"body": "Wear boots and a hard hat.", "change_note": "Hard hats."},
    )
    assert edited.status_code == 200 and edited.json()["change_note"] == "Hard hats."
    with django_capture_on_commit_callbacks(execute=True):
        again = post(c, f"{base}/policy-versions/{draft.json()['id']}/publish").json()
    assert (again["current"]["version"], again["acknowledged"], again["percent"]) == (2, 0, 0)
    assert [(v["version"], v["status"], v["acknowledged"]) for v in again["versions"]] == [
        (2, "published", 0),
        (1, "retired", 3),
    ]
    frozen = patch(c, f"{base}/policy-versions/{body['current']['id']}", {"body": "No."})
    assert frozen.status_code == 400 and "body" in frozen.json()


def test_reminders(ctx: dict[str, Any], django_capture_on_commit_callbacks: Any) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    policy = post(c, f"{base}/policies", {"title": "Remote work", "body": "Two days."}).json()
    early = post(c, f"{base}/policies/{policy['id']}/remind")
    assert early.status_code == 400 and "policy" in early.json()
    with django_capture_on_commit_callbacks(execute=True):
        post(c, f"{base}/policy-versions/{policy['draft']['id']}/publish")
    with org_context(org):
        version = PolicyVersion.objects.get(policy__public_id=policy["id"], version=1)
        acks.acknowledge(ctx["maya"], version, ctx["u_maya"])
        sofia_user = User.objects.create_user("sofia@mapleandpine.ca", name="Sofia Rossi")
        OrganisationMember.objects.create(organisation=org, user=sofia_user, role="employee")
        sofia = worker(
            org,
            legal_first_name="Sofia",
            legal_last_name="Rossi",
            email="sofia@mapleandpine.ca",
            hire_date=dt.date(2026, 12, 1),
        )
        lifecycle.activate(sofia)  # hired after the publication: no request yet
        link_matching(org, [sofia], [sofia_user])  # self-service link (M-06)
    detail = c.get(f"{base}/policies/{policy['id']}").json()
    waiting = {r["worker"]["name"]: r for r in detail["not_acknowledged"]}
    assert set(waiting) == {"Luc Tremblay", "Priya Nair", "Sofia Rossi"}
    assert waiting["Sofia Rossi"]["requested_at"] is None
    assert detail["percent"] == 25

    with django_capture_on_commit_callbacks(execute=True):
        sent = post(c, f"{base}/policies/{policy['id']}/remind")
    assert sent.status_code == 200 and sent.json()["reminded"] == 3
    reminders = Notification.objects.unscoped(reason="test").filter(
        organisation=org, title_key="notifications.hrdocs.policy_reminder"
    )
    assert sorted(n.recipient.name for n in reminders) == [
        "Luc Tremblay",
        "Priya Nair",
        "Sofia Rossi",
    ]
    assert not reminders.filter(recipient=ctx["u_maya"]).exists()
    rows = {r["worker"]["name"]: r for r in sent.json()["policy"]["not_acknowledged"]}
    assert rows["Sofia Rossi"]["requested_at"] is not None
    assert rows["Luc Tremblay"]["reminder_count"] == 1
    assert rows["Luc Tremblay"]["last_reminded_at"] is not None
    with django_capture_on_commit_callbacks(execute=True):
        twice = post(c, f"{base}/policies/{policy['id']}/remind")
    assert twice.json()["reminded"] == 0 and reminders.count() == 3
    with org_context(org):
        assert Acknowledgement.objects.filter(document_id=version.public_id).count() == 4


def test_validation_and_permissions(ctx: dict[str, Any]) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    blank = post(c, f"{base}/policies", {"title": " "})
    assert blank.status_code == 400 and "title" in blank.json()
    depts = post(c, f"{base}/policies", {"title": "Forklifts", "audience": "departments"})
    assert depts.status_code == 400 and "departments" in depts.json()
    policy = post(c, f"{base}/policies", {"title": "Code of conduct"}).json()
    empty = post(c, f"{base}/policy-versions/{policy['draft']['id']}/publish")
    assert empty.status_code == 400 and "body" in empty.json()
    renamed = patch(c, f"{base}/policies/{policy['id']}", {"description": "How we work."})
    assert renamed.status_code == 200 and renamed.json()["description"] == "How we work."

    payroll = User.objects.create_user("pay@mapleandpine.ca", name="Pay")
    OrganisationMember.objects.create(organisation=org, user=payroll, role="payroll")
    c.force_login(payroll)
    assert c.get(f"{base}/policies").status_code == 200
    assert c.get(f"{base}/policies/{policy['id']}").status_code == 200
    assert post(c, f"{base}/policies", {"title": "X"}).status_code == 403
    assert post(c, f"{base}/policies/{policy['id']}/remind").status_code == 403
    c.force_login(ctx["u_maya"])
    assert c.get(f"{base}/policies").status_code == 403


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    c, base = ctx["client"], ctx["base"]
    read = c.get(f"{base}/policies")
    assert read.status_code == 402 and read.json()["feature"] == "payroll.hr_documents.read"
    write = post(c, f"{base}/policies", {"title": "X"})
    assert write.status_code == 402 and write.json()["feature"] == "payroll.hr_documents.write"

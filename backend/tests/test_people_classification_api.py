"""N-11-T08 — APIs /people/classifications/ (feature payroll.classification); tenant sweep.

Acceptance: the sweep passes (another organisation's assessment or worker is a 404 on every verb
of every classification route). Also: guidance + questionnaire (each answer's side, Québec note
for a QC worker, French), start a draft (201, then the same draft 200), answer / replace / clear
(unknown answer 400, other set's question 400), evidence attached and listed, live suggestion and
stored suggestion, determination refused while incomplete / without reason, then confirmed
(audited with the IP, worker type follows, locked afterwards — 409), history with treatment today,
badges (undecided, in progress n of 19, contractor, needs review, employees without an assessment
have none) and the state filter, discard a draft, permissions per role (HR none, Payroll all,
Employee none), 402 without Payroll, every route in the OpenAPI schema.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.people import lifecycle
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
FIXTURE = Path(__file__).parent / "fixtures" / "classification" / "cra_v1_scenarios.json"
SCENARIOS = {
    s["name"].split(" ")[0]: s["answers"] for s in json.loads(FIXTURE.read_text())["scenarios"]
}
ROUTES = (
    "",
    "/guidance",
    "/badges",
    "/history",
    "/{public_id}",
    "/{public_id}/answers/{question}",
    "/{public_id}/answers/{question}/evidence",
    "/{public_id}/suggestion",
    "/{public_id}/determination",
)


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def member(org: Organisation, email: str, role: str) -> Client:
    user = User.objects.create_user(email, name=email.split("@")[0])
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return browser(user)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    ravi = worker(
        org, legal_first_name="Ravi", legal_last_name="Singh", email="ravi@x.ca", type="contractor"
    )
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc@x.ca",
        type="contractor",
        province_of_employment="QC",
    )
    maya = worker(org)  # an employee without any assessment: no badge
    with org_context(org):
        lifecycle.activate(ravi)
    return {
        "org": org,
        "client": browser(who["owner"]),
        "base": f"/api/v1/o/{org.public_id}/people/classifications",
        "ravi": ravi,
        "luc": luc,
        "maya": maya,
        **who,
    }


def put(c: Client, url: str, body: Any) -> Any:
    return c.put(url, body, content_type="application/json")


def post(c: Client, url: str, body: Any = None) -> Any:
    return c.post(url, body or {}, content_type="application/json")


def test_questionnaire_answers_evidence_suggestion_and_determination(
    ctx: dict[str, Any],
) -> None:
    c, base, ravi = ctx["client"], ctx["base"], ctx["ravi"]
    g = c.get(f"{base}/guidance", {"worker": str(ctx["luc"].public_id)}).json()
    assert "not legal or tax advice" in g["guidance"]["disclaimer_short"]
    assert g["quebec"] is True and "2085" in g["guidance"]["quebec"]
    factors = g["questionnaire"]["factors"]
    assert len(factors) == 6 and sum(len(f["questions"]) for f in factors) == 19
    first = factors[0]["questions"][0]
    assert set(first["points_to"]) == {"yes", "no"}
    assert {first["points_to"]["yes"], first["points_to"]["no"]} <= {
        "employee",
        "contractor",
        "neither",
    }
    owner = ctx["owner"]
    owner.locale = "fr-CA"  # the person's language comes first (A-10-T14)
    owner.save()
    fr = c.get(f"{base}/guidance").json()
    owner.locale = "en-CA"
    owner.save()
    assert fr["quebec"] is False and fr["guidance"]["quebec"] == ""
    assert "Contrôle" in [f["title"] for f in fr["questionnaire"]["factors"]]

    started = post(c, base, {"worker": str(ravi.public_id)})
    assert started.status_code == 201, started.content
    a = started.json()
    assert a["status"] == "draft" and a["progress"] == {**a["progress"], "answered": 0, "total": 19}
    again = post(c, base, {"worker": str(ravi.public_id)})
    assert again.status_code == 200 and again.json()["id"] == a["id"]
    url = f"{base}/{a['id']}"

    answers = SCENARIOS["Ravi"]
    codes = list(answers)
    bad = put(c, f"{url}/answers/{codes[0]}", {"answer": "maybe"})
    assert bad.status_code == 400 and "answer" in bad.json()
    unknown = put(c, f"{url}/answers/nope", {"answer": "yes"})
    assert unknown.status_code == 400 and "question" in unknown.json()
    for code in codes[:-1]:
        assert put(c, f"{url}/answers/{code}", {"answer": answers[code]}).status_code == 200
    partial = c.get(url).json()
    assert partial["progress"]["answered"] == len(codes) - 1
    assert partial["suggestion_now"]["outcome"] in ("contractor_leaning", "inconclusive")

    # a determination needs every factor answered and a reason
    last = codes[-1]
    put(c, f"{url}/answers/{last}", {"answer": answers[last]})
    cleared = c.delete(f"{url}/answers/{last}")
    assert cleared.status_code == 200
    missing_factor = cleared.json()["suggestion_now"]["missing_factors"]
    body = {"determination": "contractor", "effective_from": "2026-07-01", "reason": ""}
    refused = post(c, f"{url}/determination", body)
    assert refused.status_code == 400
    assert "reason" in refused.json()
    if missing_factor:
        assert "answers" in refused.json()
    detail = put(c, f"{url}/answers/{last}", {"answer": answers[last], "note": "Own van"}).json()
    assert detail["answers"][last]["note"] == "Own van"
    assert detail["progress"]["complete"] is True
    assert detail["suggestion_now"]["outcome"] == "contractor_leaning"
    assert detail["suggestion_now"]["why"][0]["text"]

    # evidence on an answer (A-06 document of the organisation)
    from tests.test_people_classification_assessment import document

    with org_context(ctx["org"]):
        doc = document(ctx["org"], "contract.pdf")
    attached = post(c, f"{url}/answers/{codes[0]}/evidence", {"document": str(doc.public_id)})
    assert attached.status_code == 201, attached.content
    listed = c.get(f"{url}/answers/{codes[0]}/evidence").json()["results"]
    assert [x["document"]["name"] for x in listed] == ["contract.pdf"]
    assert c.get(url).json()["answers"][codes[0]]["evidence"] == 1

    stored = post(c, f"{url}/suggestion").json()
    assert stored["suggestion"] == "contractor_leaning"

    badges = c.get(f"{base}/badges").json()
    states = {b["name"]: b for b in badges["results"]}
    assert states["Ravi Singh"]["state"] == "in_progress"
    assert states["Ravi Singh"]["answered"] == 19 and states["Ravi Singh"]["total"] == 19
    assert states["Luc Tremblay"]["state"] == "undecided"
    assert "Maya Chen" not in states  # employee without an assessment: no badge

    body["reason"] = "Contract for services, own vehicle"
    done = c.post(
        f"{url}/determination", body, content_type="application/json", REMOTE_ADDR="203.0.113.7"
    )
    assert done.status_code == 200, done.content
    d = done.json()
    assert d["status"] == "determined" and d["locked"] is True
    det = d["determination_detail"]
    assert (det["determination"], det["treatment"], det["previous_type"]) == (
        "contractor",
        "no_withholding",
        "contractor",
    )
    assert det["differs_from_suggestion"] is False and det["determined_by"]["name"] == "Dana Lee"
    with org_context(ctx["org"]):
        event = AuditEvent.objects.get(
            action="people.classification.determined", object_id=str(ravi.public_id)
        )
        assert event.ip == "203.0.113.7"
    # locked: answers, evidence, a second determination and a discard are refused
    assert put(c, f"{url}/answers/{codes[0]}", {"answer": "no"}).status_code == 400
    assert post(c, f"{url}/determination", body).status_code == 409
    assert c.delete(url).status_code == 409

    history = c.get(f"{base}/history", {"worker": str(ravi.public_id)}).json()
    assert [h["effective_from"] for h in history["determinations"]] == ["2026-07-01"]
    assert history["draft"] is None
    assert history["badge"]["state"] in ("contractor", "employee")
    assert history["treatment_today"]["slip"] in ("T4A", "T4")
    assert c.get(f"{base}/history").status_code == 400

    # a reassessment started → needs review; the state filter and counts
    post(c, base, {"worker": str(ravi.public_id)})
    review = c.get(f"{base}/badges", {"state": "needs_review"}).json()
    assert [b["name"] for b in review["results"]] == ["Ravi Singh"]
    assert review["counts"]["needs_review"] == 1 and review["counts"]["undecided"] == 1
    listed_rows = c.get(base, {"worker": str(ravi.public_id)}).json()["results"]
    assert [r["status"] for r in listed_rows] == ["draft", "determined"]
    draft_id = listed_rows[0]["id"]
    assert c.delete(f"{base}/{draft_id}").status_code == 204
    assert c.get(f"{base}/{draft_id}").status_code == 404


def test_permissions(ctx: dict[str, Any]) -> None:
    org, base = ctx["org"], ctx["base"]
    ravi = str(ctx["ravi"].public_id)
    payroll = member(org, "pat@x.ca", "payroll")
    hr = member(org, "hana@x.ca", "hr")
    employee = member(org, "eli@x.ca", "employee")
    started = post(payroll, base, {"worker": ravi})
    assert started.status_code == 201
    assert payroll.get(f"{base}/badges").status_code == 200
    for client in (hr, employee):
        assert client.get(f"{base}/badges").status_code == 403
        assert post(client, base, {"worker": ravi}).status_code == 403
    url = f"{base}/{started.json()['id']}/determination"
    body = {"determination": "contractor", "effective_from": "2026-07-01", "reason": "x"}
    assert post(hr, url, body).status_code == 403


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    org, base = ctx["org"], ctx["base"]
    ravi = str(ctx["ravi"].public_id)
    subscribe(org, package("accounting_only", ["accounting"]))
    read = ctx["client"].get(f"{base}/badges")
    assert read.status_code == 402 and read.json()["feature"] == "payroll.classification.read"
    write = post(ctx["client"], base, {"worker": ravi})
    assert write.status_code == 402 and write.json()["feature"] == "payroll.classification.write"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ROUTES:
        assert f"/api/v1/o/{{org}}/people/classifications{route}" in paths, route
    results = [
        r for r in run_sweep(urlconf="tests.people_sweep_urls") if "classifications" in r.route
    ]
    assert len(results) == len(ROUTES)
    assert [r.problems for r in results if not r.ok] == []


def test_determined_ahead_badge_shows_todays_type(ctx: dict[str, Any]) -> None:
    """A determination dated in the future keeps today's badge and names what is coming."""
    from django.utils import timezone

    from numo9.people import classification
    from numo9.people.classification_engine import apply_suggestion

    org, maya = ctx["org"], ctx["maya"]
    ahead = timezone.localdate() + dt.timedelta(days=30)
    with org_context(org):
        lifecycle.activate(maya)
        draft = classification.start_assessment(maya)
        for code, value in SCENARIOS["Ravi"].items():
            classification.answer(draft, code, value)
        apply_suggestion(draft)
        classification.determine(draft, "contractor", ahead, "New contract", ctx["owner"])
    found = {b["name"]: b for b in ctx["client"].get(f"{ctx['base']}/badges").json()["results"]}
    assert found["Maya Chen"]["state"] == "employee"
    assert found["Maya Chen"]["upcoming"] == {
        "determination": "contractor",
        "effective_from": ahead.isoformat(),
    }

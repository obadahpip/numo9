"""N-08-T18 — issue year-end slips to employees (self-service + email) and lock the year
"generated".

Acceptance: an employee sees their own slip only (sweep) — on the end-to-end year-end fixture
(N-08-T23: 10 employees ON / QC / BC, a contractor paid as a worker): after review → generate →
issue, every linked employee lists exactly their own T4 (a Québec employee also their RL-1, the
contractor their T4A) in self-service, and every other employee's issue id answers 404 on the slip
and on its PDF. Also: issuing is refused before the year is generated and the generated year stays
locked (no reopen, no rebuild); the employee copies are stored PDFs in object storage served as
signed URLs (an RL-1 has none); one email per employee with the PDFs attached, in the employee's
language (French for a French-speaking employee), from the organisation (A-07); issuing again
issues and emails nothing; an amendment after issue is issued again (the old issue kept, not
current) and emailed as corrected; a slip cancelled after issue disappears from self-service; the
hub overview counts the issues; the API (manage permission, 400 refusal).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.files.storage import open_object
from numo9.notifications.models import EmailMessage
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.yearend.hub import BUILDERS, overview
from numo9.yearend.issue import EMAIL_KIND, issue
from numo9.yearend.models import Slip, SlipIssue, SlipType, YearendError
from tests.yearend_fixture import year_end_2026

pytestmark = pytest.mark.django_db
LINKED = ("maya", "luc", "chloe", "kai")


def employee_client(org: Any, worker: Any, key: str) -> Client:
    from tests.people_helpers import link_user

    user = User.objects.create_user(f"{key}.self@example.ca", name=worker.display_name)
    OrganisationMember.objects.create(organisation=org, user=user, role="employee")
    with org_context(org):
        link_user(worker, user)
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def built(s3: str) -> Iterator[dict[str, Any]]:
    from numo9.payroll import constants as constants_module

    data = year_end_2026()
    for slip_type in (SlipType.T4, SlipType.T4A, SlipType.T5):
        BUILDERS[slip_type](data["year"], None)
    people = {**data["people"], "kai": data["contractors"]["kai"]}
    with org_context(data["org"]):
        people["chloe"].language = "fr-ca"
        people["chloe"].save()
    data["workers"] = people
    data["clients"] = {k: employee_client(data["org"], people[k], k) for k in LINKED}
    data["me"] = f"/api/v1/o/{data['org'].public_id}/me"
    yield data
    constants_module.clear_cache()


def emails(org: Any) -> list[EmailMessage]:
    with org_context(org):
        return list(EmailMessage.objects.filter(kind=EMAIL_KIND).order_by("id"))


def test_each_employee_sees_only_their_own_issued_slips(built: dict[str, Any]) -> None:
    from numo9.yearend.workflow import generate, reopen, review

    org, year = built["org"], built["year"]
    with pytest.raises(YearendError) as refused:
        issue(year)
    assert refused.value.error_dict["status"][0].code == "yearend.issue.not_generated"
    review(year)
    with pytest.raises(YearendError):
        issue(year)  # reviewed is not enough: the XML is generated first
    generate(year)
    result = issue(year, built["team"]["dana"])
    counts = result.as_json()
    # 10 T4 + 1 T4A held by a worker (Kai; the other two are businesses) + 3 Québec RL-1
    assert counts["by_type"] == {"t4": 10, "t4a": 1, "rl1": 3}
    assert counts["employees"] == 11 and counts["emailed"] == 11 and counts["no_email"] == 0
    # the year stays locked "generated"
    year.refresh_from_db()
    assert year.status == "generated"
    with pytest.raises(YearendError):
        reopen(year)
    with pytest.raises(YearendError):
        BUILDERS[SlipType.T4](year, None)

    with org_context(org):
        issues = list(SlipIssue.objects.filter(slip_year=year).select_related("worker"))
    by_worker: dict[int, set[str]] = defaultdict(set)
    for row in issues:
        by_worker[row.worker_id].add(str(row.public_id))
    workers = built["workers"]
    expected = {
        "maya": [("t4", "ON")],
        "luc": [("rl1", "QC"), ("t4", "QC")],
        "chloe": [("rl1", "QC"), ("t4", "QC")],
        "kai": [("t4a", "")],
    }
    for key, client in built["clients"].items():
        listed = client.get(f"{built['me']}/slips").json()["results"]
        assert sorted((r["slip_type"], r["province"]) for r in listed) == expected[key], key
        own = {r["id"] for r in listed}
        assert own == by_worker[workers[key].pk], key
        for row in listed:
            assert row["tax_year"] == 2026 and row["pdf_available"] is (row["slip_type"] != "rl1")
        # every other employee's issue: 404 on the slip and on its PDF (sweep)
        for other in issues:
            if str(other.public_id) in own:
                continue
            for suffix in ("", "/pdf"):
                answer = client.get(f"{built['me']}/slips/{other.public_id}{suffix}")
                assert answer.status_code == 404, (key, other, suffix)
                assert answer.json()["code"] == "self_service.not_found"

    # Luc: the T4 copy is a stored PDF behind a signed URL; the RL-1 has boxes and no PDF
    luc = {
        r["slip_type"]: r
        for r in built["clients"]["luc"].get(f"{built['me']}/slips").json()["results"]
    }
    t4 = built["clients"]["luc"].get(f"{built['me']}/slips/{luc['t4']['id']}").json()
    assert t4["boxes"]["14"] == "96000.00" and "sin" not in str(t4).lower()
    pdf = built["clients"]["luc"].get(f"{built['me']}/slips/{luc['t4']['id']}/pdf", {"download": 1})
    assert pdf.status_code == 200 and "attachment" in pdf.json()["url"]
    rl1 = built["clients"]["luc"].get(f"{built['me']}/slips/{luc['rl1']['id']}").json()
    assert rl1["boxes"]["A"] and rl1["report_type"] == "original"
    assert rl1["box_labels"]["A"] not in ("", "A")  # the RL-1 box names (M-06-T08)
    none = built["clients"]["luc"].get(f"{built['me']}/slips/{luc['rl1']['id']}/pdf")
    assert (none.status_code, none.json()["code"]) == (404, "self_service.slip_pdf_unavailable")
    with org_context(org):
        stored = SlipIssue.objects.get(public_id=luc["t4"]["id"])
    assert open_object(stored.file_key).read().startswith(b"%PDF")
    assert stored.file_key.startswith(f"org/{org.public_id}/")

    # one email per employee, in their language, the PDFs attached
    sent = emails(org)
    assert len(sent) == 11
    to = {e.to_email: e for e in sent}
    maya = to[workers["maya"].email]
    assert maya.subject == "Your 2026 tax slips" and "T4" in maya.text_body
    assert len(maya.attachments) == 1 and maya.attachments[0]["filename"].startswith("T4-2026-")
    chloe = to[workers["chloe"].email]
    assert chloe.language == "fr-ca" and chloe.subject == "Vos feuillets fiscaux 2026"
    assert "Relevé 1, T4" in chloe.text_body and "relevé 1 sont dans" in chloe.text_body
    assert len(chloe.attachments) == 1  # the T4 copy; the RL-1 amounts are in self-service
    assert f"/o/{org.public_id}/me/slips" in chloe.text_body

    # issuing again issues and emails nothing
    again = issue(year, built["team"]["dana"]).as_json()
    assert again["issued"] == 0 and again["emailed"] == 0 and len(emails(org)) == 11

    # an amendment after issue → issued again (old kept, not current), emailed as corrected
    from numo9.yearend.amendments import cancel_slip, change_slip

    with org_context(org):
        maya_slip = Slip.objects.get(slip_year=year, worker=workers["maya"], is_current=True)
        kai_slip = Slip.objects.get(slip_year=year, worker=workers["kai"], is_current=True)
    boxes = {**maya_slip.boxes, "14": str(Decimal(maya_slip.boxes["14"]) + 100)}
    change_slip(
        maya_slip, boxes=boxes, reason="Bonus of 31 December omitted", user=built["team"]["dana"]
    )
    cancel_slip(kai_slip, reason="Paid as an employee by mistake", user=built["team"]["dana"])
    later = issue(year, built["team"]["dana"]).as_json()
    assert later["by_type"] == {"t4": 1} and later["withdrawn"] == 1 and later["emailed"] == 1
    listed = built["clients"]["maya"].get(f"{built['me']}/slips").json()["results"]
    assert len(listed) == 1 and listed[0]["report_type"] == "amended"
    detail = built["clients"]["maya"].get(f"{built['me']}/slips/{listed[0]['id']}").json()
    assert detail["boxes"]["14"] == boxes["14"]
    with org_context(org):
        history = list(SlipIssue.objects.filter(worker=workers["maya"]).order_by("created_at"))
    assert [h.is_current for h in history] == [False, True]
    assert history[1].replaces_id == history[0].pk
    corrected = emails(org)[-1]
    assert corrected.subject == "Corrected tax slips for 2026"
    assert built["clients"]["kai"].get(f"{built['me']}/slips").json()["results"] == []
    hub = overview(org, 2026)["issue"]
    assert hub["can_issue"] is True and hub["to_issue"] == 0 and hub["employees"] == 10


def test_issue_api(built: dict[str, Any]) -> None:
    from numo9.yearend.workflow import generate, review

    client = Client()
    client.force_login(built["team"]["dana"])
    url = f"/api/v1/o/{built['org'].public_id}/payroll/year-end/2026/issue"
    refused = client.post(url)
    assert refused.status_code == 400 and refused.json()["code"] == "yearend.issue.refused"
    review(built["year"])
    generate(built["year"])
    answer = client.post(url)
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["result"]["issued"] == 14 and body["issue"]["issued"] == 14
    # an employee can't issue
    denied = built["clients"]["maya"].post(url)
    assert denied.status_code == 403

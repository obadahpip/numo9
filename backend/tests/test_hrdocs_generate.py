"""M-05-T05 — generate endpoint: produce the PDF, attach it to the worker's documents (A-06),
optional email (A-07).

Acceptance: the letter appears in the worker's Documents tab (the attachments of the
people.Worker record). Also: the GeneratedLetter row (template version, language, values typed
in, audit), the email with the PDF attached in the letter's language, no email address refused,
only registry inputs accepted, another organisation's worker / letter refused, permissions
(Payroll role reads, can't generate), 402 without Payroll, OpenAPI and the tenant sweep.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.files.models import Attachment
from numo9.hrdocs.models import GeneratedLetter, LetterTemplate
from numo9.hrdocs.seed import ensure_builtin_templates
from numo9.notifications.models import EmailMessage
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.hrdocs_helpers import employer, staff
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
INPUTS = {
    "salary.annual": "65000",
    "salary.pay_frequency": "biweekly",
    "dates.effective": "2027-01-04",
    "letter.signatory_title": "Owner",
}


@pytest.fixture
def ctx(s3: str) -> dict[str, Any]:
    org = employer()
    data = staff(org)
    ensure_builtin_templates(org)
    with org_context(org):
        offer = LetterTemplate.objects.get(key="employment_offer", language="en-ca")
    client = Client()
    owner = people(org)["owner"]
    client.force_login(owner)
    base = f"/api/v1/o/{org.public_id}/hr-documents"
    return {"org": org, "client": client, "owner": owner, "base": base, "offer": offer, **data}


def generate(ctx: dict[str, Any], **body: Any) -> Any:
    payload = {
        "worker": str(ctx["worker"].public_id),
        "template": str(ctx["offer"].public_id),
        "inputs": INPUTS,
        **body,
    }
    return ctx["client"].post(f"{ctx['base']}/letters", payload, content_type="application/json")


def test_letter_appears_in_the_worker_documents(ctx: dict[str, Any]) -> None:
    answer = generate(ctx)
    assert answer.status_code == 201, answer.content
    body = answer.json()
    assert body["template"]["key"] == "employment_offer" and body["template_version"] == 1
    assert body["language"] == "en-ca" and body["emailed_to"] == ""
    assert body["subject"] == "Offer of employment — Maple & Pine Supply Co."
    assert body["file_name"].startswith("employment-offer-") and body["file_name"].endswith(".pdf")
    assert body["inputs"] == INPUTS
    # the worker's Documents tab lists the attachments of the people.Worker record
    docs = ctx["client"].get(
        f"/api/v1/o/{ctx['org'].public_id}/files/attachments",
        {"record_type": "people.Worker", "record_id": str(ctx["worker"].public_id)},
    )
    assert docs.status_code == 200
    listed = docs.json()["results"]
    assert len(listed) == 1 and listed[0]["id"] == body["attachment"]["id"]
    assert body["document"]["name"] == body["file_name"]
    with org_context(ctx["org"]):
        letter = GeneratedLetter.objects.get(public_id=body["id"])
        assert letter.document is not None and letter.document.mime == "application/pdf"
        assert letter.created_by == ctx["owner"]
        assert Attachment.objects.filter(object_public_id=ctx["worker"].public_id).count() == 1
    assert (
        AuditEvent.objects.unscoped(reason="test")
        .filter(action="hrdocs.generatedletter.created", object_id=body["id"])
        .exists()
    )
    # list and detail
    listed = ctx["client"].get(f"{ctx['base']}/letters", {"worker": str(ctx["worker"].public_id)})
    assert [r["id"] for r in listed.json()["results"]] == [body["id"]]
    detail = ctx["client"].get(f"{ctx['base']}/letters/{body['id']}").json()
    assert detail["worker"]["name"] == "Maya Chen"


def test_optional_email_with_the_pdf_attached(ctx: dict[str, Any]) -> None:
    body = generate(ctx, email=True).json()
    assert body["emailed_to"] == "maya.chen@mapleandpine.ca"
    with org_context(ctx["org"]):
        message = EmailMessage.objects.get(public_id=body["email_message"])
    assert message.to_email == "maya.chen@mapleandpine.ca" and message.kind == "hrdocs.letter"
    assert message.subject == "Offer of employment — Maple & Pine Supply Co."
    assert "sent you a letter: Employment offer" in message.text_body
    assert message.attachments == [
        {
            "key": message.attachments[0]["key"],
            "filename": body["file_name"],
            "content_type": "application/pdf",
        }
    ]
    with org_context(ctx["org"]):
        letter = GeneratedLetter.objects.get(public_id=body["id"])
        assert letter.document is not None
        assert message.attachments[0]["key"] == letter.document.file_key


def test_refusals(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        ctx["worker"].email = ""
        ctx["worker"].save()
    no_email = generate(ctx, email=True)
    assert no_email.status_code == 400
    assert "has no email address" in no_email.json()["email"][0]
    bad = generate(ctx, inputs={"worker.sin": "046454286"})
    assert bad.status_code == 400 and "can't be typed in" in bad.json()["inputs"][0]
    other = employer("Other Co.")
    stranger = staff(other, with_position=False)["worker"]
    assert generate(ctx, worker=str(stranger.public_id)).status_code == 400
    with org_context(other):
        ensure_builtin_templates(other)
        foreign_template = LetterTemplate.objects.get(key="reference")
    assert generate(ctx, template=str(foreign_template.public_id)).status_code == 400
    assert GeneratedLetter.objects.unscoped(reason="test").count() == 0


def test_permissions(ctx: dict[str, Any]) -> None:
    payroll = User.objects.create_user("pay@mapleandpine.ca", name="Pay")
    OrganisationMember.objects.create(organisation=ctx["org"], user=payroll, role="payroll")
    hr = User.objects.create_user("hr@mapleandpine.ca", name="Hana HR")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    made = generate(ctx).json()
    ctx["client"].force_login(payroll)
    assert ctx["client"].get(f"{ctx['base']}/letters/{made['id']}").status_code == 200
    assert generate(ctx).status_code == 403
    ctx["client"].force_login(hr)
    assert generate(ctx).status_code == 201


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    answer = ctx["client"].get(f"{ctx['base']}/letters")
    assert answer.status_code == 402 and answer.json()["feature"] == "payroll.hr_documents.read"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "letters",
        "letters/check",
        "letters/{public_id}",
        "templates",
        "templates/preview",
        "templates/{public_id}",
        "fields",
    ):
        assert f"/api/v1/o/{{org}}/hr-documents/{route}" in paths
    results = run_sweep(urlconf="tests.hrdocs_sweep_urls")
    assert len(results) == 7
    assert [r.problems for r in results if not r.ok] == []

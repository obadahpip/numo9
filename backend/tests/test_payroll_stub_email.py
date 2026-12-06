"""N-05-T05 — pay stub email (employee language, organisation domain) + self-service availability.

Acceptance: email sent once per stub (integration: posting → generation job → emails). Also: the
email goes from the organisation's verified sending domain (A-07; otherwise Numo9's address with
Reply-To the organisation), in the employee's language — a French-speaking employee gets the
French email (gap-42) —, the stub's PDF attached from object storage, the self-service link for an
employee with a sign-in; an employee without an email address gets none but still has the stub in
self-service; a re-issued stub (new version) is emailed again with the reason; self-service lists
the issued stub on the posted line and serves its PDF as a signed URL (another employee's line
404).
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.notifications.models import EmailMessage, SendingDomain
from numo9.payroll import stubs as service
from numo9.payroll.models import PayStub
from numo9.payroll.stub_email import EMAIL_KIND, email_batch, email_stub
from numo9.tenancy.context import org_context
from tests.me_helpers import self_service_org, send

pytestmark = pytest.mark.django_db


def stub_emails(org: Any) -> list[EmailMessage]:
    with org_context(org):
        return list(EmailMessage.objects.filter(kind=EMAIL_KIND).order_by("id"))


def generate(t: dict[str, Any]) -> Any:
    batch = service.prepare(t["run"], t["dana"])
    service.dispatch(batch)
    batch.refresh_from_db()
    return batch


def stub_of(t: dict[str, Any], who: str) -> PayStub:
    with org_context(t["org"]):
        stub: PayStub = PayStub.objects.select_related("line").get(
            run=t["run"], worker=t[who], is_current=True
        )
    return stub


@pytest.fixture
def t(s3: str) -> dict[str, Any]:
    return self_service_org()


def test_each_stub_is_emailed_once_from_the_verified_domain(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        SendingDomain.objects.create(
            organisation=t["org"],
            domain="mapleandpine.ca",
            from_local_part="payroll",
            provider="local",
            status="verified",
        )
    batch = generate(t)
    assert batch.status == "done" and batch.ready == 2
    emails = stub_emails(t["org"])
    assert sorted(e.to_email for e in emails) == sorted([t["maya"].email, t["omar"].email])
    maya = stub_of(t, "maya")
    sent = next(e for e in emails if e.to_email == t["maya"].email)
    assert maya.emailed_at is not None and maya.email_id == sent.pk
    assert sent.from_email.endswith("<payroll@mapleandpine.ca>") and sent.reply_to == ""
    assert sent.recipient_id == t["u_maya"].pk and sent.language == "en-ca"
    assert sent.metadata == {"pay_stub": str(maya.public_id), "version": 1}
    assert sent.attachments == [
        {"key": maya.file_key, "filename": maya.file_name, "content_type": "application/pdf"}
    ]
    assert sent.subject == "Your pay stub — pay date 11 Dec 2026"
    assert "Hello Maya," in sent.text_body and "is ready" in sent.text_body
    link = f"/o/{t['org'].public_id}/me/pay?stub={maya.line.public_id}"
    assert link in sent.text_body and link in sent.html_body
    # once per stub: finishing the batch again, emailing it again or the stub again sends nothing
    service.finish(batch)
    assert email_batch(batch) == 0
    assert email_stub(maya) is None
    service.dispatch(batch)
    assert len(stub_emails(t["org"])) == 2


@pytest.mark.gap("gap-42")
def test_a_french_speaking_employee_receives_the_french_stub_email(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        t["omar"].language = "fr-ca"
        t["omar"].save()
    generate(t)
    sent = next(e for e in stub_emails(t["org"]) if e.to_email == t["omar"].email)
    assert sent.language == "fr-ca"
    assert sent.subject == "Votre talon de paie — paie du 11 déc. 2026"
    assert "Bonjour Omar," in sent.text_body and "est prêt" in sent.text_body
    assert "Le consulter dans le libre-service" in sent.html_body
    assert stub_of(t, "omar").language == "fr-ca"
    # Maya stays in English; without a verified domain the email goes from Numo9 for the employer
    other = next(e for e in stub_emails(t["org"]) if e.to_email == t["maya"].email)
    assert other.language == "en-ca" and " via " in other.from_email


def test_no_address_no_email_but_the_stub_is_in_self_service(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        t["maya"].email = ""
        t["maya"].save()
    generate(t)
    assert [e.to_email for e in stub_emails(t["org"])] == [t["omar"].email]
    maya = stub_of(t, "maya")
    assert maya.emailed_at is None and maya.status == "ready"
    listed = send(t["c_maya"], "get", f"{t['base']}/pay-stubs").json()["results"]
    row = listed[0]
    assert row["id"] == str(maya.line.public_id) and row["pdf_available"] is True
    assert row["stub"]["id"] == str(maya.public_id) and row["stub"]["version"] == 1
    home = send(t["c_maya"], "get", t["base"]).json()["cards"]["latest_pay"]
    assert home["stub"]["id"] == str(maya.public_id)
    detail = send(t["c_maya"], "get", f"{t['base']}/pay-stubs/{row['id']}").json()
    assert detail["stub"]["reissued"] is False and detail["net"] == row["net"]
    pdf = send(t["c_maya"], "get", f"{t['base']}/pay-stubs/{row['id']}/pdf", download=1)
    body = pdf.json()
    assert pdf.status_code == 200 and body["version"] == 1 and body["name"] == maya.file_name
    assert "attachment" in body["url"] and body["expires_at"]
    # another employee's line is a 404, never their stub
    omar = stub_of(t, "omar")
    guessed = send(t["c_maya"], "get", f"{t['base']}/pay-stubs/{omar.line.public_id}/pdf")
    assert (guessed.status_code, guessed.json()["code"]) == (404, "self_service.not_found")


def test_a_reissued_stub_is_emailed_again_with_the_reason(t: dict[str, Any]) -> None:
    generate(t)
    v1 = stub_of(t, "maya")
    v2 = service.reissue(v1, t["dana"], "Overtime of 30 November was missing")
    assert v2.batch is not None
    service.dispatch(v2.batch)
    emails = [e for e in stub_emails(t["org"]) if e.to_email == t["maya"].email]
    assert len(emails) == 2
    again = emails[-1]
    assert again.subject == "Corrected pay stub — pay date 11 Dec 2026"
    assert "This version 2 replaces version 1." in again.text_body
    assert "Reason: Overtime of 30 November was missing" in again.text_body
    v2.refresh_from_db()
    assert again.metadata["version"] == 2 and v2.email_id == again.pk
    listed = send(t["c_maya"], "get", f"{t['base']}/pay-stubs").json()["results"]
    assert listed[0]["stub"]["version"] == 2 and listed[0]["stub"]["reissued"] is True

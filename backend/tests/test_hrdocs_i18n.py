"""M-05-T11 — i18n; French template variant slots (gap 42).

Acceptance: the i18n gate passes (catalogues checked by check_i18n in the commit). Here: every
built-in has a French slot; a French-speaking employee's letter uses the French variant once it
is written, the English text with ``fallback`` until then; an explicit language wins; the email
goes in the letter's language; a template with no text anywhere is refused; the HR documents
messages are translated in fr-CA.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.utils import translation

from numo9.hrdocs import merge
from numo9.hrdocs.models import LetterTemplate
from numo9.notifications.models import EmailMessage
from numo9.tenancy.context import org_context
from tests.hrdocs_helpers import employer, staff
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
INPUTS = {
    "salary.annual": "72000",
    "salary.pay_frequency": "monthly",
    "dates.effective": "2027-01-01",
    "letter.signatory_title": "Propriétaire",
}
FRENCH_BODY = (
    "Bonjour {{ worker.first_name }},\n\nÀ compter du {{ dates.effective }}, votre salaire annuel "
    "de {{ position.title }} sera de {{ salary.annual }}, versé {{ salary.pay_frequency }}.\n\n"
    "{{ letter.signatory_name }}, {{ letter.signatory_title }}"
)


@pytest.fixture
def ctx(s3: str) -> dict[str, Any]:
    org = employer()
    data = staff(org, language="fr-ca", legal_first_name="Élodie", legal_last_name="Tremblay")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/hr-documents"
    rows = client.get(f"{base}/templates").json()["results"]
    by = {(r["key"], r["language"]): r for r in rows}
    return {"org": org, "client": client, "base": base, "by": by, **data}


def generate(ctx: dict[str, Any], template: dict[str, Any], **extra: Any) -> Any:
    body = {
        "worker": str(ctx["worker"].public_id),
        "template": template["id"],
        "inputs": INPUTS,
        **extra,
    }
    return ctx["client"].post(f"{ctx['base']}/letters", body, content_type="application/json")


def test_every_builtin_has_a_french_slot(ctx: dict[str, Any]) -> None:
    for key in ("employment_offer", "employment_confirmation", "salary_change", "termination",
                "reference"):  # fmt: skip
        english, french = ctx["by"][(key, "en-ca")], ctx["by"][(key, "fr-ca")]
        assert french["slot"] is True and english["slot"] is False
        assert french["i18n_key"] == english["i18n_key"] == f"hrdocs.template.{key}"


def test_french_employee_falls_back_to_english_until_the_slot_is_written(
    ctx: dict[str, Any],
) -> None:
    english = ctx["by"][("salary_change", "en-ca")]
    first = generate(ctx, english)
    assert first.status_code == 201, first.content
    assert first.json()["language"] == "en-ca" and first.json()["fallback"] is True
    checked = (
        ctx["client"]
        .post(
            f"{ctx['base']}/letters/check",
            {"worker": str(ctx["worker"].public_id), "template": english["id"], "inputs": INPUTS},
            content_type="application/json",
        )
        .json()
    )
    assert checked["fallback"] is True and checked["language"] == "en-ca"
    # the organisation writes the French variant
    slot = ctx["by"][("salary_change", "fr-ca")]
    written = (
        ctx["client"]
        .patch(
            f"{ctx['base']}/templates/{slot['id']}",
            {"subject": "Changement de votre salaire", "body": FRENCH_BODY},
            content_type="application/json",
        )
        .json()
    )
    assert written["slot"] is False and written["version"] == 2
    second = generate(ctx, english, email=True).json()
    assert second["language"] == "fr-ca" and second["fallback"] is False
    assert second["template"]["id"] == slot["id"] and second["subject"] == (
        "Changement de votre salaire"
    )
    with org_context(ctx["org"]):
        message = EmailMessage.objects.get(public_id=second["email_message"])
    assert message.language == "fr-ca" and "vous a envoyé une lettre" in message.text_body
    # an explicit language wins
    forced = generate(ctx, slot, language="en-ca").json()
    assert forced["language"] == "en-ca" and forced["template"]["id"] == english["id"]


def test_a_template_without_text_is_refused(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        empty = LetterTemplate(organisation=ctx["org"], name="Empty", letter_type="other")
        empty.save()
    refused = generate(ctx, {"id": str(empty.public_id)})
    assert refused.status_code == 400 and "has no text yet" in refused.json()["template"][0]


def test_messages_are_translated() -> None:
    with translation.override("fr-ca"):
        labels = {str(f.label) for f in merge.FIELDS}
        groups = {str(g) for g in merge.GROUP_LABELS.values()}
    with translation.override("en-ca"):
        english = {str(f.label) for f in merge.FIELDS}
    assert "Salaire annuel" in labels and "Organisation" in groups
    assert len(labels & english) <= 3  # Email / Dates / Organisation-like words aside

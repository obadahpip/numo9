"""M-05-T06 — the missing-field check returns the list before generation.

Acceptance: a missing salary is listed. Also: no primary position → position and manager fields
listed with the reason, no manager → its own hint, profile / settings / typed-in hints, French
labels, the check endpoint (nothing stored), generate refused with the same list (400
hrdocs.letter.missing_fields), and ready once everything is filled.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.files.models import Document
from numo9.hrdocs.generate import LetterMissingFields, check_letter, generate_letter
from numo9.hrdocs.models import GeneratedLetter, LetterTemplate
from numo9.hrdocs.seed import ensure_builtin_templates
from numo9.tenancy.context import org_context
from tests.hrdocs_helpers import employer, staff
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
FULL = {
    "salary.annual": "72000",
    "salary.pay_frequency": "monthly",
    "dates.effective": "2027-01-01",
    "letter.signatory_name": "Dana Lee",
    "letter.signatory_title": "Owner",
}


def template(org: Any, key: str) -> LetterTemplate:
    ensure_builtin_templates(org)
    with org_context(org):
        found: LetterTemplate = LetterTemplate.objects.get(key=key, language="en-ca")
        return found


def keys(result: Any) -> list[str]:
    return [m.key for m in result.missing]


def test_missing_salary_is_listed() -> None:
    org = employer()
    maya = staff(org)["worker"]
    raise_letter = template(org, "salary_change")
    inputs = {k: v for k, v in FULL.items() if not k.startswith("salary.")}
    with org_context(org):
        result = check_letter(maya, raise_letter, inputs=inputs)
    assert not result.ready
    assert keys(result) == ["salary.annual", "salary.pay_frequency"]
    salary = result.missing[0]
    assert (salary.label, salary.group_label, salary.typed) == ("Annual salary", "Salary", True)
    assert salary.hint == "Type it in for this letter."
    with org_context(org):
        done = check_letter(maya, raise_letter, inputs=FULL)
    assert done.ready and done.missing == [] and done.filled == 10


def test_position_manager_profile_and_settings_hints() -> None:
    org = employer()
    data = staff(org, with_position=False, address_line1="", city="")
    offer = template(org, "employment_offer")
    with org_context(org):
        result = check_letter(data["worker"], offer, inputs=FULL)
    assert keys(result) == [
        "worker.address",
        "position.title",
        "position.department",
        "manager.full_name",
    ]
    hints = {m.key: m.hint for m in result.missing}
    assert hints["worker.address"] == "Add it on the employee's profile."
    assert hints["position.title"] == "Maya Chen has no primary position on 1 Jan 2027."
    assert hints["manager.full_name"] == hints["position.title"]
    # a position without a manager has its own hint
    full = staff(employer("Second Co."))
    with org_context(full["worker"].organisation):
        assignment = full["worker"].assignments.get()
        assignment.manager = None
        assignment.save()
        second = check_letter(
            full["worker"], template(full["worker"].organisation, "employment_offer"), inputs=FULL
        )
    assert keys(second) == ["manager.full_name"]
    assert second.missing[0].hint.startswith("Their position has no manager")
    # organisation settings
    with org_context(org):
        reference = template(org, "reference")
        result = check_letter(data["worker"], reference, inputs=FULL)
    assert "worker.termination_date" in keys(result)
    bare = employer("Bare Co.")
    from numo9.orgsettings.service import get_settings

    with org_context(bare):
        settings = get_settings(bare)
        settings.phone, settings.email = "", ""
        settings.save()
        worker = staff(bare)["worker"]
        result = check_letter(worker, template(bare, "employment_confirmation"), inputs=FULL)
    assert keys(result) == ["org.phone", "org.email"]
    assert result.missing[0].hint == "Add it in the organisation settings."


def test_french_labels() -> None:
    org = employer()
    maya = staff(org)["worker"]
    with org_context(org):
        french = LetterTemplate(
            organisation=org,
            key="salary_change",
            letter_type="salary_change",
            language="fr-ca",
            name="Changement de salaire",
            body="Votre salaire : {{ salary.annual }}.",
        )
        french.save()
        result = check_letter(maya, french, language="fr-ca")
    assert [(m.label, m.group_label, m.hint) for m in result.missing] == [
        ("Salaire annuel", "Salaire", "Saisissez-le pour cette lettre.")
    ]


def test_generate_is_refused_with_the_list(s3: str) -> None:
    org = employer()
    maya = staff(org)["worker"]
    raise_letter = template(org, "salary_change")
    with org_context(org), pytest.raises(LetterMissingFields) as error:
        generate_letter(maya, raise_letter, inputs={"dates.effective": "2027-01-01"})
    assert [m.key for m in error.value.missing] == [
        "salary.annual",
        "salary.pay_frequency",
        "letter.signatory_name",
        "letter.signatory_title",
    ]
    assert error.value.code == "hrdocs.letter.missing_fields"
    assert GeneratedLetter.objects.unscoped(reason="test").count() == 0
    assert Document.objects.unscoped(reason="test").count() == 0


def test_check_endpoint_and_generate_400(s3: str) -> None:
    org = employer()
    maya = staff(org)["worker"]
    raise_letter = template(org, "salary_change")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/hr-documents/letters"
    payload: dict[str, Any] = {
        "worker": str(maya.public_id),
        "template": str(raise_letter.public_id),
        "inputs": {"dates.effective": "2027-01-01", "letter.signatory_title": "Owner"},
    }
    checked = client.post(f"{base}/check", payload, content_type="application/json").json()
    assert checked["ready"] is False and checked["filled"] == 8 and checked["language"] == "en-ca"
    assert checked["missing"] == [
        {
            "key": "salary.annual",
            "label": "Annual salary",
            "group": "salary",
            "group_label": "Salary",
            "typed": True,
            "hint": "Type it in for this letter.",
        },
        {
            "key": "salary.pay_frequency",
            "label": "Pay frequency",
            "group": "salary",
            "group_label": "Salary",
            "typed": True,
            "hint": "Type it in for this letter.",
        },
    ]
    refused = client.post(base, payload, content_type="application/json")
    assert refused.status_code == 400
    body = refused.json()
    assert body["code"] == "hrdocs.letter.missing_fields"
    assert body["detail"] == (
        "Fill in the missing fields before generating: Annual salary, Pay frequency."
    )
    assert [m["key"] for m in body["missing"]] == ["salary.annual", "salary.pay_frequency"]
    payload["inputs"].update({"salary.annual": "72000", "salary.pay_frequency": "monthly"})
    ready = client.post(f"{base}/check", payload, content_type="application/json").json()
    assert ready["ready"] is True and ready["missing"] == [] and ready["filled"] == 10
    assert ready["language"] == "en-ca" and ready["fallback"] is False
    assert ready["template"] == {"id": str(raise_letter.public_id), "name": "Salary change"}
    assert client.post(base, payload, content_type="application/json").status_code == 201

"""M-05-T12 — acceptance: generate a letter with employee data.

The PDF of a letter generated through the API (stored in the organisation's documents and
attached to the worker) contains the employee's name and salary — read back from object storage
with pdfplumber, as a person would read it. Also on the same PDF: Letter page size and the
0.75 in margins (gap-43), the position, manager, organisation and dates; the French variant for
a French-speaking employee (gap-42).
"""

from __future__ import annotations

import io
from typing import Any

import pdfplumber
import pytest
from django.test import Client

from numo9.files.storage import open_object
from numo9.hrdocs.models import GeneratedLetter
from numo9.tenancy.context import org_context
from tests.hrdocs_helpers import employer, staff
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
LETTER = (612, 792)  # 8.5 × 11 in in points
MARGIN = 0.75 * 72


@pytest.fixture
def ctx(s3: str) -> dict[str, Any]:
    org = employer()
    data = staff(org)
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/hr-documents"
    templates = {
        (r["key"], r["language"]): r for r in client.get(f"{base}/templates").json()["results"]
    }
    return {"org": org, "client": client, "base": base, "templates": templates, **data}


def generate(ctx: dict[str, Any], key: str, worker: Any, **inputs: str) -> dict[str, Any]:
    answer = ctx["client"].post(
        f"{ctx['base']}/letters",
        {
            "worker": str(worker.public_id),
            "template": ctx["templates"][(key, "en-ca")]["id"],
            "inputs": inputs,
        },
        content_type="application/json",
    )
    assert answer.status_code == 201, answer.content
    body: dict[str, Any] = answer.json()
    return body


def stored_pdf(ctx: dict[str, Any], letter_id: str) -> Any:
    with org_context(ctx["org"]):
        letter = GeneratedLetter.objects.get(public_id=letter_id)
        assert letter.document is not None
        data = open_object(letter.document.file_key).read()
    assert data.startswith(b"%PDF")
    return pdfplumber.open(io.BytesIO(data))


def flat(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


@pytest.mark.gap("gap-43")
def test_salary_change_letter_contains_the_employee_name_and_salary(ctx: dict[str, Any]) -> None:
    letter = generate(
        ctx,
        "salary_change",
        ctx["worker"],
        **{
            "salary.annual": "72000",
            "salary.pay_frequency": "biweekly",
            "dates.effective": "2027-01-01",
            "letter.signatory_title": "Owner",
        },
    )
    with stored_pdf(ctx, letter["id"]) as pdf:
        assert len(pdf.pages) == 1
        page = pdf.pages[0]
        assert (round(page.width), round(page.height)) == LETTER
        text = flat(page.extract_text())
        body_chars = [c for c in page.chars if c["top"] < page.height - MARGIN]
        assert min(c["x0"] for c in page.chars) >= MARGIN - 1
        assert max(c["x1"] for c in page.chars) <= page.width - MARGIN + 1
        assert min(c["top"] for c in body_chars) >= MARGIN - 1
    for expected in (
        "Maya Chen",  # the employee's name
        "Dear Maya,",
        "$72,000.00",  # the salary typed in for this letter
        "every two weeks",
        "Warehouse Lead",  # the primary position (M-02)
        "1 Jan 2027",
        "Maple & Pine Supply Co. Ltd.",  # letterhead (organisation settings)
        "200 Bay St",
        "Dana Lee Owner",  # the user who generated it signs by default
    ):
        assert expected in text, expected
    # it is the worker's document
    docs = (
        ctx["client"]
        .get(
            f"/api/v1/o/{ctx['org'].public_id}/files/attachments",
            {"record_type": "people.Worker", "record_id": str(ctx["worker"].public_id)},
        )
        .json()["results"]
    )
    assert [d["id"] for d in docs] == [letter["attachment"]["id"]]


@pytest.mark.gap("gap-42")
def test_french_speaking_employee_gets_the_french_letter(ctx: dict[str, Any]) -> None:
    slot = ctx["templates"][("employment_confirmation", "fr-ca")]
    ctx["client"].patch(
        f"{ctx['base']}/templates/{slot['id']}",
        {
            "subject": "Attestation d’emploi — {{ worker.full_name }}",
            "body": "À qui de droit,\n\nNous confirmons que {{ worker.full_name }} travaille chez "
            "{{ org.legal_name }} depuis le {{ worker.hire_date }} comme {{ position.title }}, "
            "au salaire annuel de {{ salary.annual }}.",
        },
        content_type="application/json",
    )
    with org_context(ctx["org"]):
        ctx["worker"].language = "fr-ca"
        ctx["worker"].save()
    letter = generate(ctx, "employment_confirmation", ctx["worker"], **{"salary.annual": "65000"})
    assert letter["language"] == "fr-ca" and letter["fallback"] is False
    with stored_pdf(ctx, letter["id"]) as pdf:
        text = flat(pdf.pages[0].extract_text())
    for expected in ("Maya Chen", "65 000,00 $", "5 janv. 2026", "Warehouse Lead", "Page 1 de 1"):
        assert expected in text, expected

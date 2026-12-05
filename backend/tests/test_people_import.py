"""M-01-T15 — worker import (CSV / XLSX): mapping, stable external_id, non-destructive updates,
dry-run report, SIN validated.

Acceptance: re-importing the same file → 0 changes; invalid SIN rows are reported with their row
number. Also: headers suggested in English and French (and from the export), dry run writes
nothing, create / update / unchanged, match by External ID then employee number (never name),
blank cell keeps, __CLEAR__ empties, SIN never in the report, duplicate rows and SINs in the file,
temporary SIN needs expiry, vocabularies (type, language, province names, pay method), a
province change becomes a move, status changes refused, required fields for new workers, XLSX,
the endpoint (dry run, apply, permissions), registration with the B-03 framework.
"""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
from django.test import Client
from openpyxl import Workbook

from numo9.imports.fields import get_entity
from numo9.imports.mapping import as_columns, suggest
from numo9.imports.parser import parse_file
from numo9.people import pii
from numo9.people.importing import import_workers
from numo9.people.models import Worker
from numo9.people.provinces import history
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.journal_helpers import people
from tests.people_helpers import SIN_A, SIN_B, SIN_TEMP, worker

pytestmark = pytest.mark.django_db

HEADER = (
    "External ID,Employee number,Legal first name,Legal last name,Type,Email,"
    "Province of employment,Hire date,SIN,Pay method"
)
FILE = "\n".join(
    [
        HEADER,
        "ADP-001,,Maya,Chen,employee,maya@mapleandpine.ca,ON,2024-03-04,046 454 286,direct deposit",
        "ADP-002,,Julien,Tremblay,employé,julien@mapleandpine.ca,Québec,2025-01-12,,chèque",
        "ADP-003,,Grace,Okafor,contractor,,BC,2025-06-01,046 454 287,cheque",
    ]
)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def run(org: Organisation, text: str, apply: bool = True, name: str = "workers.csv") -> Any:
    sheet = parse_file(text.encode("utf-8"), name).sheet
    columns = as_columns(suggest("people.worker", sheet.headers))
    with org_context(org):
        return import_workers(sheet, columns, apply=apply, filename=name)


def actions(report: Any) -> list[tuple[int, str]]:
    return [(r.row, r.action.value) for r in report.rows]


def test_registered_and_headers_suggested() -> None:
    entity = get_entity("people.worker")
    assert {"external_id", "employee_number"} == {f.key for f in entity.fields if f.match_key}
    suggested = as_columns(
        suggest("people.worker", ("Prénom", "Nom de famille", "NAS", "Date d'embauche", "Courriel"))
    )
    assert suggested == {
        "Prénom": "legal_first_name",
        "Nom de famille": "legal_last_name",
        "NAS": "sin",
        "Date d'embauche": "hire_date",
        "Courriel": "email",
    }


def test_dry_run_writes_nothing_and_reports_bad_sin_with_row(org: Organisation) -> None:
    report = run(org, FILE, apply=False)
    assert actions(report) == [(2, "create"), (3, "create"), (4, "error")]
    [error] = report.rows[2].errors
    assert error.field == "sin" and "check-digit" in error.message
    with org_context(org):
        assert Worker.objects.count() == 0
    assert SIN_A not in json.dumps([r.changes for r in report.rows])
    assert report.rows[0].changes["sin"] == [None, {"masked": True}]


def test_apply_then_reimport_changes_nothing(org: Organisation) -> None:
    first = run(org, FILE)
    assert first.counts == {"create": 2, "update": 0, "unchanged": 0, "error": 1}
    with org_context(org):
        maya = Worker.objects.get(external_id="ADP-001")
        julien = Worker.objects.get(external_id="ADP-002")
    assert pii.plain_sin(maya) == SIN_A and maya.pay_method == "direct_deposit"
    assert julien.province_of_employment == "QC" and julien.pay_method == "cheque"
    again = run(org, FILE)
    assert again.counts == {"create": 0, "update": 0, "unchanged": 2, "error": 1}
    assert again.changed == 0


def test_non_destructive_updates_and_clear(org: Organisation) -> None:
    run(org, FILE)
    update = "\n".join(
        [
            "External ID,Legal first name,Email,Phone,SIN",
            "ADP-001,,,416 555 0142,130 692 544",
            "ADP-002,Jules,__CLEAR__,,",
        ]
    )
    report = run(org, update)
    assert actions(report) == [(2, "update"), (3, "update")]
    assert report.rows[0].changes == {
        "phone": ["", "416 555 0142"],
        "sin": [{"masked": True}, {"masked": True}],
    }
    with org_context(org):
        maya = Worker.objects.get(external_id="ADP-001")
        julien = Worker.objects.get(external_id="ADP-002")
    assert maya.legal_first_name == "Maya" and maya.email == "maya@mapleandpine.ca"
    assert maya.phone == "+14165550142" and pii.plain_sin(maya) == SIN_B
    assert julien.legal_first_name == "Jules" and julien.email == ""


def test_matching_by_number_never_by_name(org: Organisation) -> None:
    existing = worker(org, employee_number="E-0042")
    report = run(
        org,
        "Employee number,Legal first name,Legal last name,Province of employment,Hire date\n"
        "e-0042,Maya,Chen-Li,ON,2026-01-05\n"
        ",Maya,Chen,ON,2026-01-05\n",
    )
    assert actions(report) == [(2, "update"), (3, "create")]
    existing.refresh_from_db()
    assert existing.legal_last_name == "Chen-Li"


def test_row_problems(org: Organisation) -> None:
    worker(org, sin=SIN_A, employee_number="E-0001")
    text = "\n".join(
        [
            "External ID,Legal first name,Legal last name,Province of employment,Hire date,"
            "SIN,SIN expiry,Type,Language,Status",
            "X-1,Ann,Lee,ON,2026-01-05,046454286,,employee,en,active",
            "X-2,Bo,Ng,ON,2026-01-05," + SIN_TEMP + ",,employee,fr,draft",
            "X-3,Cy,Oh,ON,2026-01-05,130692544,,robot,en,draft",
            "X-4,Di,Po,Mars,2026/13/01,,,employee,klingon,draft",
            "X-5,,Qu,ON,2026-01-05,,,employee,en,draft",
            "X-1,Ann,Lee,ON,2026-01-05,,,employee,en,draft",
            "X-6,Ed,Ru,ON,2026-01-05,130692544,,employee,en,draft",
            "X-7,Fay,Su,ON,2026-01-05,130692544,,employee,en,draft",
        ]
    )
    report = run(org, text, apply=False)
    by_row = {r.row: r for r in report.rows}
    assert [e.code for e in by_row[2].errors] == ["people.import.invalid"]  # duplicate SIN
    assert "already has this SIN" in by_row[2].errors[0].message
    assert by_row[3].errors[0].field == "sin_expiry"
    assert by_row[4].errors[0].code == "people.import.type"
    assert {e.code for e in by_row[5].errors} == {
        "people.import.province",
        "people.import.date",
        "people.import.language",
    }
    assert by_row[6].errors[0].code == "people.import.required"
    assert by_row[7].errors[0].code == "people.import.duplicate_row"
    assert by_row[8].action.value == "create"
    assert by_row[9].errors[0].code == "people.import.duplicate_sin"
    assert "Row 8" in by_row[9].errors[0].message


def test_province_change_is_a_move_and_status_change_refused(org: Organisation) -> None:
    run(org, FILE)
    report = run(
        org,
        "External ID,Province of employment,Status\nADP-001,BC,\nADP-002,,active\n",
    )
    assert report.rows[0].action.value == "update"
    assert report.rows[0].changes == {"province_of_employment": ["ON", "BC"]}
    assert report.rows[1].errors[0].code == "people.import.status_change"
    with org_context(org):
        maya = Worker.objects.get(external_id="ADP-001")
        assert [h.province for h in history(maya)] == ["ON", "BC"]
        assert maya.province_of_employment == "BC"


def xlsx(rows: list[list[str]]) -> bytes:
    book = Workbook()
    sheet: Any = book.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_endpoint_dry_run_apply_and_permissions(org: Organisation) -> None:
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/people/workers/import"
    content = xlsx(
        [
            ["External ID", "Legal first name", "Legal last name", "Province", "Hire date", "SIN"],
            ["ADP-9", "Maya", "Chen", "ON", "2024-03-04", "046454286"],
        ]
    )
    upload = io.BytesIO(content)
    upload.name = "workers.xlsx"
    answer = client.post(base, {"file": upload})
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["applied"] is False and body["counts"]["error"] == 1  # Province ≠ employment
    assert SIN_A not in answer.content.decode()
    mapping = dict(body["columns"])
    mapping["Province"] = "province_of_employment"
    upload = io.BytesIO(content)
    upload.name = "workers.xlsx"
    applied = client.post(base, {"file": upload, "columns": json.dumps(mapping), "apply": "true"})
    assert applied.json()["counts"]["create"] == 1 and applied.json()["applied"] is True
    with org_context(org):
        assert Worker.objects.filter(external_id="ADP-9").exists()
    from numo9.accounts.models import User

    payroll = User.objects.create_user("pay@mapleandpine.ca", name="Pay")
    OrganisationMember.objects.create(organisation=org, user=payroll, role="payroll")
    other = Client()
    other.force_login(payroll)
    upload = io.BytesIO(content)
    upload.name = "workers.xlsx"
    assert other.post(base, {"file": upload}).status_code == 403

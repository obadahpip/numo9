"""M-01-T11 (backend part) — the worker list for the Employees screen: export without SIN, saved
views, 1,000 workers in one page.

Acceptance: the export has no SIN column (also when asked for); 1,000 workers list in < 1 s.
Also: CSV (BOM, headers = import labels) and XLSX (text cells), filters apply to the export,
column choice and order, saved views can be stored for ``people.workers``.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import time
from typing import Any

import pytest
from django.test import Client
from openpyxl import load_workbook

from numo9.people.models import Worker
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.people_helpers import SIN_A, make_sin, worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}/people/workers"}


def test_export_csv_never_has_the_sin(ctx: dict[str, Any]) -> None:
    worker(ctx["org"], sin=SIN_A, status="active")
    worker(ctx["org"], legal_first_name="Julien", legal_last_name="Tremblay", status="draft")
    response = ctx["client"].get(
        f"{ctx['base']}/export",
        {"columns": "employee_number,sin,legal_last_name,bank_account,status", "status": "active"},
    )
    assert response.status_code == 200
    assert response["Content-Disposition"].startswith('attachment; filename="workers-')
    text = response.content.decode("utf-8")
    assert text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    assert rows == [["Employee number", "Legal last name", "Status"], ["E-0001", "Chen", "Active"]]
    assert SIN_A not in text and "286" not in text


def test_export_xlsx_default_columns(ctx: dict[str, Any]) -> None:
    worker(ctx["org"], sin=SIN_A, employee_number="0100")
    response = ctx["client"].get(f"{ctx['base']}/export", {"file_type": "xlsx"})
    sheet = load_workbook(io.BytesIO(response.content)).active
    values = [[c.value for c in row] for row in sheet.iter_rows()]
    assert values[0] == [
        "Employee number",
        "Legal last name",
        "Legal first name",
        "Type",
        "Province of employment",
        "Hire date",
        "Pay method",
        "Status",
    ]
    assert values[1][0] == "0100" and sheet["A2"].number_format == "@"
    assert all(SIN_A not in str(v) for row in values for v in row)


def test_saved_views_for_the_worker_list(ctx: dict[str, Any]) -> None:
    response = ctx["client"].post(
        f"/api/v1/o/{ctx['org'].public_id}/views",
        {
            "list": "people.workers",
            "name": "Ontario hourly",
            "filters": {"province": "ON"},
            "columns": ["employee_number", "display_name"],
            "sort": ["name"],
            "density": "compact",
        },
        content_type="application/json",
    )
    assert response.status_code == 201, response.content


def test_thousand_workers_in_under_a_second(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with org_context(org):
        Worker.objects.bulk_create(
            Worker(
                organisation=org,
                employee_number=f"E-{n:04d}",
                legal_first_name=f"First{n}",
                legal_last_name=f"Last{n:04d}",
                province_of_employment="ON",
                hire_date=dt.date(2026, 1, 5),
                status="active",
                sin_last3=make_sin(n)[-3:],
            )
            for n in range(1, 1001)
        )
    ctx["client"].get(ctx["base"], {"limit": 10})  # warm caches (entitlements, permissions)
    started = time.perf_counter()
    response = ctx["client"].get(ctx["base"], {"limit": 1000})
    elapsed = time.perf_counter() - started
    assert response.status_code == 200 and len(response.json()["results"]) == 1000
    assert elapsed < 1.0, f"{elapsed:.3f} s"

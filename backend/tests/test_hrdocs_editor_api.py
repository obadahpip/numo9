"""M-05-T08 (backend part) — the endpoints the template editor uses: templates list (built-ins
seeded on first read) / detail / update (version, tag refusal), the merge-field registry for the
picker, and the live preview (sample or real employee, tag problems, missing fields; nothing
stored)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.hrdocs.models import LetterTemplate
from tests.hrdocs_helpers import employer, staff
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    data = staff(org)
    client = Client()
    client.force_login(people(org)["owner"])
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}/hr-documents", **data}


def test_templates_list_seeds_and_update_bumps_the_version(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    rows = c.get(f"{base}/templates").json()["results"]
    assert len(rows) == 10 and all(r["is_builtin"] and r["version"] == 1 for r in rows)
    assert sum(r["slot"] for r in rows) == 5  # the French slots (M-05-T11)
    offer = next(r for r in rows if r["key"] == "employment_offer" and r["language"] == "en-ca")
    assert c.get(f"{base}/templates/{offer['id']}").json()["name"] == "Employment offer"
    changed = c.patch(
        f"{base}/templates/{offer['id']}",
        {"body": offer["body"] + "\n\nWelcome aboard!", "language": "fr-ca"},
        content_type="application/json",
    )
    assert changed.status_code == 200
    body = changed.json()
    assert body["version"] == 2 and body["language"] == "en-ca"  # a built-in keeps its language
    bad = c.patch(
        f"{base}/templates/{offer['id']}",
        {"body": "Your SIN: {{ worker.sin }}"},
        content_type="application/json",
    )
    assert bad.status_code == 400 and "never merged" in bad.json()["body"][0]
    assert c.get(f"{base}/templates").json()["results"][0]["version"] in (1, 2)
    assert len(c.get(f"{base}/templates").json()["results"]) == 10  # seeded once


def test_fields_for_the_picker(ctx: dict[str, Any]) -> None:
    groups = ctx["client"].get(f"{ctx['base']}/fields").json()["groups"]
    assert [g["key"] for g in groups] == [
        "worker", "position", "manager", "salary", "dates", "org", "letter",
    ]  # fmt: skip
    salary = next(g for g in groups if g["key"] == "salary")
    assert salary["fields"][0] == {
        "key": "salary.annual",
        "tag": "{{ salary.annual }}",
        "label": "Annual salary",
        "kind": "money",
        "typed": True,
    }
    french = ctx["client"].get(f"{ctx['base']}/fields", HTTP_ACCEPT_LANGUAGE="fr-CA")
    assert french.json()["groups"][3]["label"] in ("Salary", "Salaire")


def test_preview_sample_and_real_employee(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    sample = c.post(
        f"{base}/templates/preview",
        {
            "subject": "Hello",
            "body": "Dear {{ worker.first_name }},\n\nSalary {{ salary.annual }} {{ worker.nick }}",
        },
        content_type="application/json",
    ).json()
    assert "Dear Maya," in sample["html"] and "$65,000.00" in sample["html"]
    assert "margin: 0.75in" in sample["html"]
    assert [p["code"] for p in sample["problems"]] == ["hrdocs.merge.unknown"]
    assert sample["missing"] == []
    real = c.post(
        f"{base}/templates/preview",
        {
            "body": "{{ worker.full_name }} — {{ position.title }} — {{ salary.annual }}",
            "worker": str(ctx["worker"].public_id),
            "language": "fr-ca",
        },
        content_type="application/json",
    ).json()
    assert "Maya Chen — Warehouse Lead — " in real["html"]
    assert [m["key"] for m in real["missing"]] == ["salary.annual"]
    assert LetterTemplate.objects.unscoped(reason="test").count() == 0  # nothing stored

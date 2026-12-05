"""M-05-T03 — merge-field registry (worker, position, manager, salary, dates, org) with safe
sandboxed rendering.

Acceptance: an unknown tag is rejected; no code execution. Also (security): template-language
syntax, attribute access, expressions and SIN / bank / date-of-birth tags refused; values escaped
and never re-read as a template; every built-in template valid. Values: every group resolved from
the records, typed-in inputs win over the compensation provider seam, French formatting.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.hrdocs import merge
from numo9.hrdocs.merge import (
    Compensation,
    MergeContext,
    MergeError,
    register_compensation_provider,
    render_html,
    render_text,
    resolve,
    tags_in,
    unregister_compensation_provider,
    validate,
)
from numo9.hrdocs.models import LetterTemplate, LetterType
from numo9.hrdocs.seed import load_seed
from numo9.tenancy.context import org_context
from tests.hrdocs_helpers import employer, staff

pytestmark = pytest.mark.django_db
D = dt.date
TODAY = D(2026, 12, 5)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    return {"org": org, **staff(org)}


def codes(text: str) -> list[str]:
    return [r.code for r in validate(text)]


def test_registry_covers_the_groups_and_never_sensitive_fields() -> None:
    assert {f.group for f in merge.FIELDS} == set(merge.GROUPS)
    assert not merge.FORBIDDEN & set(merge.REGISTRY)
    assert {
        "salary.annual", "salary.hourly", "salary.pay_frequency", "dates.effective",
        "dates.last_day", "letter.signatory_name", "letter.signatory_title",
    } == merge.INPUT_KEYS  # fmt: skip


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello {{ worker.nickname }}", ["hrdocs.merge.unknown"]),
        ("{{ worker.__class__.__mro__ }}", ["hrdocs.merge.unknown"]),
        ("{{ 7*7 }}", ["hrdocs.merge.unknown"]),
        ("{{ worker.first_name|upper }}", ["hrdocs.merge.unknown"]),
        ("{{ org.legal_name.upper() }}", ["hrdocs.merge.unknown"]),
        ("{% load static %}{% debug %}", ["hrdocs.merge.syntax"] * 4),
        ("{# hidden #}", ["hrdocs.merge.syntax", "hrdocs.merge.syntax"]),
        ("SIN {{ worker.sin }}", ["hrdocs.merge.forbidden"]),
        ("{{worker.bank_account}}", ["hrdocs.merge.forbidden"]),
        ("Born {{ worker.date_of_birth }}", ["hrdocs.merge.forbidden"]),
        ("Dear {{ worker.first_name", ["hrdocs.merge.unclosed"]),
        ("Dear {{ worker.first_name }} and {{worker.last_name}}", []),
    ],
)
def test_unknown_and_unsafe_tags_are_rejected(text: str, expected: list[str]) -> None:
    assert codes(text) == expected


def test_template_save_refuses_a_bad_tag(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]), pytest.raises(MergeError) as error:
        LetterTemplate(
            organisation=ctx["org"],
            name="Bad",
            letter_type=LetterType.OTHER,
            body="Your SIN is {{ worker.sin }}",
        ).save()
    detail = error.value.error_dict["body"][0]
    assert detail.code == "hrdocs.merge.forbidden" and detail.params == {"tag": "worker.sin"}
    with org_context(ctx["org"]), pytest.raises(MergeError) as error:
        LetterTemplate(
            organisation=ctx["org"], name="Bad", letter_type="other", subject="{{ x.y }}"
        ).save()
    assert error.value.error_dict["subject"][0].code == "hrdocs.merge.unknown"


def test_every_builtin_template_is_valid() -> None:
    for row in load_seed()["templates"]:
        assert validate(row["subject"]) == [] and validate(row["body"]) == [], row["key"]
        assert tags_in(row["body"])


def test_no_code_execution_and_values_escaped() -> None:
    values = {"worker.full_name": "{{ org.legal_name }} <script>alert(1)</script>"}
    out = render_html("Dear {{ worker.full_name }}, <b>{{ worker.unknown }}</b>", values)
    assert out == (
        "<p>Dear {{ org.legal_name }} &lt;script&gt;alert(1)&lt;/script&gt;, "
        "&lt;b&gt;&lt;/b&gt;</p>"
    )
    assert render_text("Hi {{ worker.full_name }}", values).startswith("Hi {{ org.legal_name }}")
    text = "Line one\nline two\n\n\nSecond {{ worker.address }}"
    assert render_html(text, {"worker.address": "88 Queen St W\nUnit 4"}) == (
        "<p>Line one<br>line two</p>\n<p>Second 88 Queen St W<br>Unit 4</p>"
    )


def test_values_of_every_group(ctx: dict[str, Any]) -> None:
    user = type("U", (), {"name": "Dana Lee"})()
    context = MergeContext(
        ctx["org"],
        ctx["worker"],
        inputs={"salary.annual": "65000", "salary.pay_frequency": "biweekly",
                "dates.effective": "2027-01-04", "letter.signatory_title": "Owner"},
        user=user,
        today=TODAY,
    )  # fmt: skip
    values = resolve(context, merge.REGISTRY)
    assert values == {
        "worker.first_name": "Maya",
        "worker.last_name": "Chen",
        "worker.full_name": "Maya Chen",
        "worker.employee_number": ctx["worker"].employee_number,
        "worker.email": "maya.chen@mapleandpine.ca",
        "worker.address": "88 Queen St W",
        "worker.city_line": "Toronto ON  M5H 2N2",
        "worker.province_name": "Ontario",
        "worker.hire_date": "5 Jan 2026",
        "worker.termination_date": None,
        "position.title": "Warehouse Lead",
        "position.department": "Operations",
        "manager.full_name": "Omar Haddad",
        "manager.title": "Operations Manager",
        "salary.annual": "$65,000.00",
        "salary.hourly": None,
        "salary.pay_frequency": "every two weeks",
        "dates.today": "5 Dec 2026",
        "dates.effective": "4 Jan 2027",
        "dates.last_day": None,
        "org.legal_name": "Maple & Pine Supply Co. Ltd.",
        "org.display_name": "Maple & Pine Supply Co.",
        "org.address": "200 Bay St\nSuite 1200",
        "org.city_line": "Toronto ON  M5J 2J5",
        "org.phone": "(416) 555-0100",
        "org.email": "hr@mapleandpine.ca",
        "letter.signatory_name": "Dana Lee",
        "letter.signatory_title": "Owner",
    }
    # before the position starts there is none (the effective date drives the lookup)
    early = MergeContext(ctx["org"], ctx["worker"], inputs={"dates.effective": "2025-12-01"})
    assert resolve(early, ["position.title", "manager.full_name"]) == {
        "position.title": None,
        "manager.full_name": None,
    }


def test_french_formatting(ctx: dict[str, Any]) -> None:
    context = MergeContext(
        ctx["org"], ctx["worker"], language="fr-ca", today=TODAY,
        inputs={"salary.annual": "72000", "salary.pay_frequency": "monthly"},
    )  # fmt: skip
    values = resolve(context, ["salary.annual", "dates.today", "salary.pay_frequency"])
    assert values == {
        "salary.annual": "72 000,00 $",
        "dates.today": "5 déc. 2026",
        "salary.pay_frequency": "chaque mois",
    }


def test_compensation_provider_seam(ctx: dict[str, Any]) -> None:
    def provider(worker: Any, day: dt.date) -> Compensation | None:
        if worker.pk != ctx["worker"].pk:
            return None
        return Compensation(Decimal("61000"), Decimal("31.28"), "semi_monthly")

    register_compensation_provider(provider)
    try:
        context = MergeContext(ctx["org"], ctx["worker"], today=TODAY)
        values = resolve(context, ["salary.annual", "salary.hourly", "salary.pay_frequency"])
        assert values == {
            "salary.annual": "$61,000.00",
            "salary.hourly": "$31.28",
            "salary.pay_frequency": "twice a month",
        }
        typed = MergeContext(ctx["org"], ctx["worker"], inputs={"salary.annual": "70,500.50"})
        assert resolve(typed, ["salary.annual"]) == {"salary.annual": "$70,500.50"}
        other = MergeContext(ctx["org"], ctx["manager"])
        assert resolve(other, ["salary.annual"]) == {"salary.annual": None}
    finally:
        unregister_compensation_provider(provider)
    bad = MergeContext(
        ctx["org"], ctx["worker"], inputs={"salary.annual": "lots", "dates.effective": "soon"}
    )
    assert resolve(bad, ["salary.annual", "dates.effective"]) == {
        "salary.annual": None,
        "dates.effective": None,
    }
    with pytest.raises(KeyError):
        resolve(bad, ["worker.sin"])

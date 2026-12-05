"""K-06-T02 — PackDefinition (ordered sections from the section registry, options) and PackRun
(snapshot time, status, file).

Acceptance: the migration applies. Also: sections validated and normalised (stable ids, known
types, cleaned options, every problem listed), the registry other apps register into (an
FN-05-style "financing" section joins a definition and renders), pack options and default
parameters, unique names, the run's checks (published needs a finished run with its file and
snapshot), a published run is frozen, K-06's own section types render their content.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from numo9.packs.models import PackDefinition, PackFrozen, PackRun, RunState, RunStatus
from numo9.packs.sections import (
    OptionSpec,
    PackDefinitionInvalid,
    SectionContent,
    SectionContext,
    SectionType,
    register_section,
    registry,
    validate_sections,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.assurance_helpers import refined
from tests.pack_helpers import YEAR, definition

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Refined Interiors Inc.")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


def test_tables_exist() -> None:
    tables = connection.introspection.table_names()
    assert {"packs_packdefinition", "packs_packrun"} <= set(tables)


def test_definition_defaults_and_normalised_sections(org: Organisation) -> None:
    item = definition(org)
    item.refresh_from_db()
    assert item.options == {
        "cover": True,
        "contents": True,
        "title": "",
        "subtitle": "",
        "branding": "practice",
    }
    assert item.default_params == {"period": "last_financial_year", "book": "accounting"}
    assert [s["key"] for s in item.sections] == [
        "report", "report", "report", "kpis", "commentary", "report", "report"
    ]  # fmt: skip
    assert all(s["id"] for s in item.sections)
    assert item.sections[0]["options"] == {"report": "profit_and_loss", "budget": None}
    ids = [s["id"] for s in item.sections]
    again = validate_sections(item.sections)
    assert [s["id"] for s in again] == ids  # stable


def test_every_section_problem_listed() -> None:
    with pytest.raises(PackDefinitionInvalid) as raised:
        validate_sections(
            [
                {"key": "nope"},
                {"options": {}},
                {"key": "report", "options": {}},
                {"key": "report", "options": {"report": "general_ledger"}},
                {"key": "commentary", "options": {"colour": "red"}},
            ]
        )
    assert [e.code for e in raised.value.error_list] == [
        "packs.sections.unknown",
        "packs.sections.key_missing",
        "packs.sections.options",
        "packs.sections.options",
        "packs.sections.options",
    ]
    with pytest.raises(PackDefinitionInvalid):
        validate_sections({"key": "report"})


def test_bad_options_and_params(org: Organisation) -> None:
    with pytest.raises(ValidationError):
        definition(org, options={"branding": "rainbow"})
    with pytest.raises(ValidationError):
        definition(org, "B", default_params={"book": "both"})


def test_names_unique_with_case_ignored(org: Organisation) -> None:
    definition(org, "Board pack")
    with pytest.raises(IntegrityError), transaction.atomic():
        PackDefinition.objects.create(organisation=org, name="board PACK")


def test_other_apps_register_sections(org: Organisation) -> None:
    """The H-13 / FN-05 hook: a section type registered by another app."""

    def render(context: SectionContext) -> SectionContent:
        return SectionContent(
            "metrics",
            "Financing",
            {"metrics": [{"label": "Loans", "value": "1000.00", "format": "money"}]},
        )

    register_section(
        SectionType(
            key="financing",
            label="Financing",
            render=render,
            options=(OptionSpec("show_schedule", "bool", default=True),),
            feature="finance.loans.read",
            owner="finance",
        )
    )
    try:
        item = definition(org, sections=[{"key": "financing", "options": {"show_schedule": "0"}}])
        assert item.sections[0]["options"] == {"show_schedule": False}
        assert "financing" in [s.key for s in registry]
        content = registry.get("financing").render(SectionContext(org, YEAR, {}))
        assert content.as_dict()["kind"] == "metrics"
        assert registry.get("financing").summary()["owner"] == "finance"
    finally:
        registry.unregister("financing")


def test_run_checks_and_freeze(org: Organisation) -> None:
    pack = definition(org)
    run = PackRun.objects.create(organisation=org, definition=pack, params={"book": "accounting"})
    assert (run.status, run.state) == (RunStatus.QUEUED, RunState.DRAFT)
    with pytest.raises(IntegrityError), transaction.atomic():
        PackRun.objects.filter(pk=run.pk).update(state=RunState.PUBLISHED)
    run.status, run.snapshot_at, run.file_key = RunStatus.SUCCEEDED, timezone.now(), "org/x.pdf"
    run.state = RunState.PUBLISHED
    run.save()
    run.error = "changed"
    with pytest.raises(PackFrozen):
        run.save()
    with pytest.raises(PackFrozen):
        run.delete()
    for field, value in (("status", "done"), ("state", "final")):
        with pytest.raises(IntegrityError), transaction.atomic():
            PackRun.objects.create(organisation=org, definition=pack, **{field: value})


def test_builtin_sections_render() -> None:
    books = refined(registration=False, conversion=False)
    org = books["org"]
    with org_context(org):
        commentary = registry.get("commentary")
        text = commentary.render(
            SectionContext(org, YEAR, commentary.clean_options({"text": "One.\n\n Two  lines\n"}))
        )
        assert text.as_dict() == {
            "kind": "text",
            "title": "Commentary",
            "body": {"paragraphs": ["One.", "Two lines"]},
        }
        kpis = registry.get("kpis").render(SectionContext(org, YEAR, {})).body["metrics"]
        values = {m["key"]: m["value"] for m in kpis}
        assert values["expenses"] == "994.17" and values["net_income"] == "-994.17"
        assert values["cash"] == "-994.17"
        report = registry.get("report")
        pnl = report.render(
            SectionContext(org, YEAR, report.clean_options({"report": "profit_and_loss"}))
        )
        assert pnl.kind == "report" and pnl.body["report"] == "profit_and_loss"
        assert pnl.body["params"]["date_from"] == "2026-01-01"
        bs: Any = report.render(
            SectionContext(org, YEAR, report.clean_options({"report": "balance_sheet"}))
        )
        assert bs.body["params"]["as_of"] == "2026-12-31"

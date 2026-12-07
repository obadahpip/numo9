"""T-04-T06 — the generated data dictionary: every model described, pages current, CI check."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command

from numo9.platform import datadict_descriptions
from numo9.platform.management.commands import datadict_docs as command


def test_every_numo9_model_has_a_description() -> None:
    missing = [m._meta.label for m in command.numo9_models() if not command.description(m)]
    assert missing == []


def test_descriptions_come_from_the_docstring_first() -> None:
    journal = apps.get_model("ledger", "JournalEntry")
    assert command._own_docstring(journal)
    assert command.description(journal) == " ".join(
        journal.__doc__.strip().split("\n\n")[0].split()  # type: ignore[union-attr]
    )
    account = apps.get_model("ledger", "Account")
    assert command._own_docstring(account) == ""  # Django's generated signature is not a doc
    assert command.description(account) == datadict_descriptions.DESCRIPTIONS["ledger.Account"]


def test_app_page_has_diagram_tables_and_columns() -> None:
    pages = command.render_all()
    ledger = pages["ledger.md"]
    assert ledger.startswith("# General ledger (`ledger`)")
    assert "```mermaid\nerDiagram" in ledger
    assert 'ledger_journalline }o--|| ledger_account : "account"' in ledger
    assert "tenancy_organisation :" not in ledger  # ubiquitous relations stay out of diagrams
    assert "## `ledger_account` — Account { #ledger-account }" in ledger
    assert "Hand-written notes: [data dictionary](../data-dictionary.md#ledger-account)." in ledger
    assert (
        "| `organisation_id` | ForeignKey | no | Organisation. | `tenancy_organisation` (PROTECT) |"
        in ledger
    )
    assert "Choices: `asset`, `liability`, `equity`, `revenue`, `expense`." in ledger
    index = pages["index.md"]
    assert "| [General ledger](ledger.md) |" in index
    assert set(pages) == {
        f"{label}.md" for label in {m._meta.app_label for m in command.numo9_models()}
    } | {"index.md"}


def test_check_passes_on_the_committed_pages() -> None:
    call_command("datadict_docs", "--check")


def test_check_fails_for_an_undescribed_model(monkeypatch: pytest.MonkeyPatch) -> None:
    trimmed = dict(datadict_descriptions.DESCRIPTIONS)
    trimmed.pop("ledger.Account")
    monkeypatch.setattr(command, "DESCRIPTIONS", trimmed)
    with pytest.raises(CommandError, match=r"ledger.Account has no description"):
        call_command("datadict_docs", "--check")


def test_check_fails_for_stale_entries_and_outdated_pages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        command, "DESCRIPTIONS", {**datadict_descriptions.DESCRIPTIONS, "ledger.Nope": "x"}
    )
    (tmp_path / "ledger.md").write_text("# old\n", encoding="utf-8")
    (tmp_path / "gone.md").write_text("# old app\n", encoding="utf-8")
    with pytest.raises(CommandError) as failure:
        call_command("datadict_docs", "--check", "--output", str(tmp_path))
    text = str(failure.value)
    assert "ledger.Nope, which is not a model" in text
    assert "ledger.md is out of date" in text
    assert "gone.md belongs to no app any more" in text


def test_problems_reports_pages_missing_from_the_nav() -> None:
    pages = {"index.md": "", "ledger.md": ""}
    issues = command.problems(pages, "reference/schema/index.md\n")
    assert "reference/schema/ledger.md is not in the mkdocs.yml nav." in issues

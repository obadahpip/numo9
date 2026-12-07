"""scripts/i18n/sync_catalogues.py — merge, stale French, XLIFF 2.0 (X-01-T13, ADR-0021).

Acceptance: changing an English string marks its French entry needs_review.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from tools import i18n_sync
from tools.i18n_sync import Entry, merge_state

ROOT = Path(__file__).resolve().parents[2]


def catalogues(tmp: Path, en: Any, fr: Any) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "en-CA.json").write_text(json.dumps(en), encoding="utf-8")
    (tmp / "fr-CA.json").write_text(json.dumps(fr), encoding="utf-8")
    return tmp


def run(messages: Path, state_dir: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setitem(
        i18n_sync.SURFACES, "frontend", lambda: i18n_sync.frontend_entries(messages)
    )
    i18n_sync.sync(["frontend"], state_dir=state_dir, xliff_dir=None)
    state = i18n_sync.load_state(state_dir / "frontend.json")
    return {key: value["status"] for key, value in state.items()}


def test_changing_an_english_string_marks_its_french_needs_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_dir = tmp_path / "state"
    en = {"sales": {"invoice": {"title": "Invoice", "due": "Due date", "new": "New"}}}
    fr = {"sales": {"invoice": {"title": "Facture", "due": "Date d’échéance", "new": "New"}}}
    messages = catalogues(tmp_path / "m", en, fr)
    assert run(messages, state_dir, monkeypatch) == {
        "sales.invoice.title": "translated",
        "sales.invoice.due": "translated",
    }  # "new" is still the English placeholder: missing (not stored)

    en["sales"]["invoice"]["title"] = "Tax invoice"
    catalogues(messages, en, fr)
    statuses = run(messages, state_dir, monkeypatch)
    assert statuses["sales.invoice.title"] == "needs_review"
    assert statuses["sales.invoice.due"] == "translated"
    # Still needs review on the next sync until the French is edited…
    assert run(messages, state_dir, monkeypatch)["sales.invoice.title"] == "needs_review"
    # …then it is translated again, against the new English.
    fr["sales"]["invoice"]["title"] = "Facture fiscale"
    catalogues(messages, en, fr)
    assert run(messages, state_dir, monkeypatch)["sales.invoice.title"] == "translated"


def test_merge_rules() -> None:
    entry = Entry("a.b", "Save", "Enregistrer")
    first = merge_state([entry], {})
    assert first["a.b"]["status"] == "translated"
    approved = {"a.b": {**first["a.b"], "status": "approved"}}
    assert merge_state([entry], approved)["a.b"]["status"] == "approved"  # unchanged
    assert merge_state([Entry("a.b", "Save all", "Enregistrer")], approved)["a.b"]["status"] == (
        "needs_review"
    )
    assert merge_state([Entry("a.b", "Save", "")], approved)["a.b"]["status"] == "missing"
    assert merge_state([Entry("a.b", "Save", "Save")], {})["a.b"]["status"] == "missing"
    # An approved identical text (e.g. "Date") stays approved.
    same = Entry("c.d", "Date", "Date")
    date = i18n_sync.source_hash("Date")
    kept = {"c.d": {"hash": date, "fr": date, "status": "approved"}}
    assert merge_state([same], kept)["c.d"]["status"] == "approved"
    assert merge_state([Entry("e.f", "x", "y", fuzzy=True)], {})["e.f"]["status"] == "needs_review"


def test_state_file_is_one_line_per_key_and_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    state = merge_state([Entry("a.b", "Save", "Enregistrer"), Entry("a.c", "X", "")], {})
    i18n_sync.write_state(path, state)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "{" and lines[-1] == "}" and len(lines) == 3  # missing not stored
    loaded = i18n_sync.load_state(path)
    assert loaded == {"a.b": state["a.b"]}
    i18n_sync.set_status(path, "a.b", "approved")
    assert i18n_sync.load_state(path)["a.b"]["status"] == "approved"
    with pytest.raises(ValueError):
        i18n_sync.set_status(path, "a.b", "great")


def test_backend_entries_read_fuzzy_and_plurals(tmp_path: Path) -> None:
    po = tmp_path / "fr_CA" / "LC_MESSAGES" / "django.po"
    po.parent.mkdir(parents=True)
    po.write_text(
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        'msgid "Invoice"\nmsgstr "Facture"\n\n'
        '#, fuzzy\nmsgid "Invoices due"\nmsgstr "Factures"\n\n'
        'msgid "%(n)s day"\nmsgid_plural "%(n)s days"\nmsgstr[0] "%(n)s jour"\nmsgstr[1] ""\n\n'
        'msgid "Bill"\nmsgstr ""\n',
        encoding="utf-8",
    )
    state = merge_state(i18n_sync.backend_entries(tmp_path), {})
    by_status = sorted(value["status"] for value in state.values())
    assert by_status == ["missing", "missing", "needs_review", "translated"]


def test_xliff_2_export_and_import(tmp_path: Path) -> None:
    entries = [
        Entry("sales.invoice.title", "Invoice", "Facture"),
        Entry("sales.invoice.due", "Due date", ""),
        Entry("sales.invoice.total", "Total {amount}", "Total {amount}"),
    ]
    state = merge_state(entries, {})
    state["sales.invoice.title"]["status"] = "needs_review"
    text = i18n_sync.to_xliff("frontend", entries, state)
    assert 'version="2.0"' in text and 'srcLang="en-CA"' in text and 'trgLang="fr-CA"' in text
    assert 'subState="numo9:needs_review"' in text
    assert i18n_sync.read_xliff(text) == {"sales.invoice.title": "Facture"}
    returned = text.replace(
        "<source>Due date</source>", "<source>Due date</source><target>Échéance</target>"
    )
    messages = catalogues(
        tmp_path / "m",
        {"sales": {"invoice": {"title": "Invoice", "due": "Due date"}}},
        {"sales": {"invoice": {"title": "Facture", "due": "Due date"}}},
    )
    assert i18n_sync.import_frontend_xliff(returned, messages) == 1
    fr = json.loads((messages / "fr-CA.json").read_text(encoding="utf-8"))
    assert fr["sales"]["invoice"]["due"] == "Échéance"


def test_gettext_keys_get_xliff_safe_ids() -> None:
    assert i18n_sync._unit_id("sales.invoice.title") == "sales.invoice.title"
    assert i18n_sync._unit_id("Can't save: %(name)s").startswith("po-")


def test_script_runs_on_the_repository_catalogues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sys.path.insert(0, str(ROOT / "scripts" / "i18n"))
    import sync_catalogues  # type: ignore[import-not-found,unused-ignore]

    monkeypatch.setattr(i18n_sync, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(i18n_sync, "XLIFF_DIR", tmp_path / "xlf")
    monkeypatch.setattr(i18n_sync, "sync", lambda surfaces, xliff_dir: {"frontend": {"total": 1}})
    assert sync_catalogues.main(["--no-xliff"]) == 0
    assert "frontend: total 1" in capsys.readouterr().out

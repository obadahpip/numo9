"""E-05-T18 — accuracy measurement over a labelled fixture set (≥ 50 documents, EN / FR).

Acceptance: the report shows ≥ 80 % field accuracy — ``manage.py capture_accuracy`` reads the 70
labelled synthetic documents with the on-server engine and every labelled field counts (a field not
found is wrong). Also: no wrong field is shown High, the hard (poor photo) group is measured on
its own, normalisation of values, the Markdown report and the command's failure below the minimum.
Needs Tesseract (eng + fra); skips with a reason where it is missing.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.capture.accuracy import measure, normalise, report_markdown
from numo9.capture.providers.onserver import OnServerProvider, tesseract_available

FIXTURES = Path(__file__).parent / "fixtures" / "capture"
needs_tesseract = pytest.mark.skipif(
    not tesseract_available(), reason="tesseract (eng+fra) is not installed"
)


def test_the_set_has_at_least_50_labelled_documents_in_english_and_french() -> None:
    labels = json.loads((FIXTURES / "labels.json").read_text("utf-8"))
    assert len(labels) >= 50
    languages = [label["language"] for label in labels.values()]
    assert languages.count("en") >= 25 and languages.count("fr") >= 25
    assert {label["kind"] for label in labels.values()} == {
        "invoice",
        "till",
        "scan",
        "photo",
        "hard",
    }


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("56.5", "56.50"),
        ("HYDRO - QUEBEC", "Hydro-Québec"),
        ("INV-0012", "inv 0012"),
        ("2026-11-14", "2026-11-14"),
    ],
)
def test_values_are_compared_normalised(a: str, b: str) -> None:
    assert normalise(a) == normalise(b)


def test_different_values_differ() -> None:
    assert normalise("56.50") != normalise("56.05")


@needs_tesseract
def test_the_report_shows_at_least_80_percent_field_accuracy(tmp_path: Path) -> None:
    result = measure(FIXTURES, OnServerProvider())
    assert result.documents >= 50
    assert result.overall.total >= 500
    assert result.overall.rate >= 0.80, result.misses
    assert result.wrong_flagged == 1.0  # no wrong value is shown High
    assert result.by_kind["hard"].rate >= 0.80
    assert result.by_language["fr"].rate >= 0.80 and result.by_language["en"].rate >= 0.80
    text = report_markdown(result, provider="onserver", date="2026-12-02")
    assert "**Field accuracy:" in text and "## By field" in text and "| hard |" in text


@needs_tesseract
def test_the_command_writes_the_report_and_fails_below_the_minimum(tmp_path: Path) -> None:
    folder = tmp_path / "set"
    folder.mkdir()
    labels = json.loads((FIXTURES / "labels.json").read_text("utf-8"))
    chosen = {name: labels[name] for name in ("01-invoice-en.pdf", "02-invoice-fr.pdf")}
    for name in chosen:
        (folder / name).write_bytes((FIXTURES / name).read_bytes())
    (folder / "labels.json").write_text(json.dumps(chosen), "utf-8")
    out = io.StringIO()
    report = tmp_path / "report.md"
    call_command("capture_accuracy", folder=folder, markdown=report, stdout=out)
    assert "2 documents" in out.getvalue() and "100.0 %" in out.getvalue()
    assert report.read_text("utf-8").startswith("# Capture field accuracy")
    chosen["01-invoice-en.pdf"]["total"] = "999.99"
    chosen["01-invoice-en.pdf"]["subtotal"] = "1.00"
    # every field of the French invoice now "expected" as something it doesn't print
    wrong = dict.fromkeys((k for k in chosen["02-invoice-fr.pdf"] if k not in ("kind",)), "x")
    chosen["02-invoice-fr.pdf"] = {**chosen["02-invoice-fr.pdf"], **wrong}
    (folder / "labels.json").write_text(json.dumps(chosen), "utf-8")
    with pytest.raises(CommandError, match="below 80%"):
        call_command("capture_accuracy", folder=folder, stdout=io.StringIO())

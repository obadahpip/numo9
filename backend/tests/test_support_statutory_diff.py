"""T-05H-T32 — statutory update loader and ``manage.py statutory_diff --edition``: the diff of a
test edition lists every changed value — payroll tables (against the N-12 edition in force on the
effective date), sales-tax components, CCA classes and corporate rates — and nothing else."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from numo9.support.statutory import StatutoryEditionError, load_edition, statutory_diff

pytestmark = pytest.mark.django_db
EDITIONS = Path(__file__).resolve().parents[1] / "numo9" / "payroll" / "data" / "editions"


@pytest.fixture
def edition(tmp_path: Path) -> Path:
    call_command("load_payroll_edition", "--seed", "--activate", stdout=StringIO())
    payroll = json.loads((EDITIONS / "t4127-2026-07.json").read_text(encoding="utf-8"))
    payroll["metadata"].update(
        tax_year=2027, edition_name="T4127 January 2027 (test)", effective_from="2027-01-01"
    )
    for row in payroll["statutory"]:
        if (row["plan"], row["code"]) == ("CPP", "ympe"):
            row["value"] = "76000"
    payroll["federal"][0]["upper"] = "59700"
    (tmp_path / "t4127-2027-01.json").write_text(json.dumps(payroll), encoding="utf-8")
    bundle = {
        "edition": "2027-Q1 (test)",
        "effective": "2027-01-01",
        "source": "Test edition",
        "payroll": "t4127-2027-01.json",
        "tax_components": [
            {"key": "gst", "rate": "5.000"},  # same value written differently: no change
            {"key": "hst_on", "rate": "14"},
        ],
        "cca_classes": [{"class_no": "8", "rate": "25"}, {"class_no": "10", "rate": "30.00"}],
        "corporate_rates": [
            {
                "jurisdiction": "ON",
                "rate_type": "small_business",
                "rate": "2.2",
                "business_limit": "600000",
            }
        ],
    }
    path = tmp_path / "edition.json"
    path.write_text(json.dumps(bundle), encoding="utf-8")
    return path


def test_diff_lists_every_changed_value(edition: Path) -> None:
    entries = statutory_diff(load_edition(edition))
    found = {(e.section, e.key, e.field, e.old, e.new, e.change) for e in entries}
    assert found == {
        ("payroll.statutory", "CPP ympe", "value", "74600", "76000", "changed"),
        ("payroll.federal", "bracket 1", "upper", "58523", "59700", "changed"),
        ("tax_components", "hst_on", "rate", "13", "14", "changed"),
        ("cca_classes", "8", "rate", "20", "25", "changed"),
        ("corporate_rates", "ON small_business", "business_limit", "500000", "600000", "changed"),
    }


def test_command_prints_the_human_readable_diff(edition: Path) -> None:
    out = StringIO()
    call_command("statutory_diff", "--edition", str(edition), stdout=out)
    text = out.getvalue()
    assert "Statutory edition 2027-Q1 (test) — effective 2027-01-01" in text
    assert "changed  CPP ympe · value: 74600 → 76000" in text
    assert "changed  hst_on · rate: 13 → 14" in text
    assert "changed  8 · rate: 20 → 25" in text
    assert "5 value(s) differ" in text
    as_json = StringIO()
    call_command("statutory_diff", "--edition", str(edition), "--json", stdout=as_json)
    assert len(json.loads(as_json.getvalue())["changes"]) == 5


def test_new_values_are_listed_as_added(tmp_path: Path) -> None:
    path = tmp_path / "e.json"
    path.write_text(
        json.dumps(
            {
                "effective": "2027-04-01",
                "cca_classes": [{"class_no": "60", "rate": "30", "method": "db"}],
            }
        )
    )
    entries = statutory_diff(load_edition(path))
    assert {(e.key, e.field, e.new, e.change) for e in entries} == {
        ("60", "rate", "30", "added"),
        ("60", "method", "db", "added"),
    }


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("not json", "not a readable JSON"),
        ('{"effective": "soon", "cca_classes": []}', "YYYY-MM-DD"),
        ('{"effective": "2027-01-01"}', "changes nothing"),
        ('{"effective": "2027-01-01", "cca_classes": [{"rate": "1"}]}', "has no class_no"),
        ('{"effective": "2027-01-01", "payroll": "missing.json"}', "not found"),
    ],
)
def test_bad_editions_are_refused(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content)
    with pytest.raises(StatutoryEditionError, match=message):
        load_edition(path)
    with pytest.raises(CommandError, match=message):
        call_command("statutory_diff", "--edition", str(path))

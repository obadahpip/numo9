"""N-12-T11 — ``manage.py load_payroll_edition`` (CI fixture loading).

Acceptance: loads a January and a July 2026 edition (here synthetic files; the seeded 2026
editions are loaded in tests/test_payroll_seed_editions.py, N-12-T12). Also: idempotent re-run,
dry run, invalid file → report and failure with nothing stored, activation date.
"""

from __future__ import annotations

import datetime as dt
import io
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.payroll.models import EditionStatus, PayrollEdition
from numo9.payroll.resolver import edition_for
from tests.payroll_helpers import payload_bytes, payload_xlsx, sample_payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    january = tmp_path / "edition-2026-01.json"
    january.write_bytes(payload_bytes(sample_payload()))
    july = tmp_path / "edition-2026-07.xlsx"
    july.write_bytes(payload_xlsx(sample_payload(effective_from="2026-07-01")))
    return january, july


def run(*args: str) -> str:
    out = io.StringIO()
    call_command("load_payroll_edition", *args, stdout=out, stderr=io.StringIO())
    return out.getvalue()


def test_loads_and_activates_january_and_july(files: tuple[Path, Path]) -> None:
    out = run(*map(str, files), "--activate")
    assert "loaded" in out
    january, july = PayrollEdition.objects.order_by("effective_from")
    assert january.status == EditionStatus.SUPERSEDED
    assert july.status == EditionStatus.ACTIVE
    assert edition_for("ON", dt.date(2026, 7, 17)) == july
    assert edition_for("ON", dt.date(2026, 2, 1)) == january


def test_rerun_is_idempotent(files: tuple[Path, Path]) -> None:
    run(*map(str, files), "--activate")
    out = run(*map(str, files), "--activate")
    assert out.count("skipped") == 2
    assert PayrollEdition.objects.count() == 2


def test_load_without_activate_then_activate_on_rerun(files: tuple[Path, Path]) -> None:
    run(str(files[0]))
    assert PayrollEdition.objects.get().status == EditionStatus.VALIDATED
    run(str(files[0]), "--activate")
    assert PayrollEdition.objects.get().status == EditionStatus.ACTIVE


def test_effective_from_option(files: tuple[Path, Path]) -> None:
    run(str(files[1]), "--activate", "--effective-from", "2026-07-15")
    assert PayrollEdition.objects.get().effective_from == dt.date(2026, 7, 15)


def test_dry_run_stores_nothing(files: tuple[Path, Path]) -> None:
    out = run(str(files[0]), "--dry-run")
    assert "is valid (dry run)" in out
    assert PayrollEdition.objects.count() == 0


def test_invalid_file_fails_with_the_report_and_stores_nothing(tmp_path: Path) -> None:
    payload = sample_payload()
    payload["statutory"][3]["value"] = "4230.47"
    bad = tmp_path / "bad.json"
    bad.write_bytes(payload_bytes(payload))
    err = io.StringIO()
    with pytest.raises(CommandError):
        call_command("load_payroll_edition", str(bad), stdout=io.StringIO(), stderr=err)
    assert "statutory:4:value" in err.getvalue()
    assert "payroll.validate.maximum" in err.getvalue()
    assert PayrollEdition.objects.count() == 0


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(CommandError):
        run(str(tmp_path / "nope.json"))

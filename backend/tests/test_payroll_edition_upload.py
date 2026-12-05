"""N-12-T06 — checksum and duplicate-upload guard (with the upload → draft → validated flow).

Acceptance: the same file twice → "already uploaded". Also: the checksum is the file's SHA-256; a
malformed file creates nothing; a clean file becomes a validated edition with its figures; a file
with semantic problems stays a draft with its report; the stored figures rebuild the document.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest

from numo9.payroll.editions import (
    checksum_of,
    edition_document,
    reopen_edition,
    upload_edition,
    validate_edition,
)
from numo9.payroll.models import EditionStatus, PayrollEdition, PayrollError
from numo9.payroll.parser import parse_edition
from tests.payroll_helpers import payload_bytes, payload_xlsx, sample_payload

pytestmark = pytest.mark.django_db


def sorted_payload(payload: dict[str, Any]) -> dict[str, Any]:
    def key(row: dict[str, Any]) -> list[tuple[str, str]]:
        return sorted((name, str(value)) for name, value in row.items())

    return {k: sorted(v, key=key) if isinstance(v, list) else v for k, v in payload.items()}


def test_checksum_is_sha256() -> None:
    assert checksum_of(b"abc") == hashlib.sha256(b"abc").hexdigest()


def test_same_file_twice_is_already_uploaded() -> None:
    data = payload_bytes(sample_payload())
    first = upload_edition(data, "edition.json")
    assert first.edition is not None
    with pytest.raises(PayrollError) as caught:
        upload_edition(data, "renamed.json")
    error = caught.value.error_dict["file"][0]
    assert error.code == "payroll.edition.duplicate"
    assert "already uploaded" in error.message % (error.params or {})
    assert PayrollEdition.objects.count() == 1


def test_same_figures_in_another_file_are_a_different_upload() -> None:
    payload = sample_payload()
    upload_edition(payload_bytes(payload), "edition.json")
    second = upload_edition(payload_xlsx(payload), "edition.xlsx")
    assert second.edition is not None and second.edition.source_format == "xlsx"


def test_clean_upload_is_validated_with_its_figures() -> None:
    data = payload_bytes(sample_payload())
    result = upload_edition(data, "edition.json")
    edition = result.edition
    assert result.errors == [] and edition is not None
    edition.refresh_from_db()
    assert edition.status == EditionStatus.VALIDATED
    assert edition.validated_at is not None
    assert edition.checksum == checksum_of(data)
    assert edition.tax_year == 2026 and edition.name == "Test edition 2026-01-01"
    assert edition.federalbrackets.count() == 5
    assert edition.provincialbrackets.count() == 26
    assert edition.statutoryconstants.count() == 25
    assert edition.metadata["confirmation"] == "as confirmed by client/CRA T4127"
    parsed = parse_edition(data, "edition.json").document
    assert parsed is not None
    assert sorted_payload(edition_document(edition).to_payload()) == sorted_payload(
        parsed.to_payload()
    )


def test_malformed_file_creates_nothing() -> None:
    payload = sample_payload()
    payload["federal"][0]["rate"] = "14"
    result = upload_edition(payload_bytes(payload), "edition.json")
    assert result.edition is None
    assert result.report[0]["sheet"] == "federal" and result.report[0]["row"] == 1
    assert PayrollEdition.objects.count() == 0


def test_inconsistent_file_stays_a_draft_with_its_report() -> None:
    payload = sample_payload()
    payload["statutory"][3]["value"] = "4230.47"
    result = upload_edition(payload_bytes(payload), "edition.json")
    edition = result.edition
    assert edition is not None and edition.status == EditionStatus.DRAFT
    assert [e["code"] for e in edition.validation_report] == ["payroll.validate.maximum"]
    # fixing the stored figure and validating again moves it on
    row = edition.statutoryconstants.get(plan="CPP", code="max_contribution")
    row.value = row.value.__class__("4230.45")
    row.save()
    assert validate_edition(edition) == []
    assert edition.status == EditionStatus.VALIDATED and edition.validation_report == []


def test_reopen_and_only_drafts_are_validated() -> None:
    edition = upload_edition(payload_bytes(sample_payload()), "e.json").edition
    assert edition is not None
    with pytest.raises(PayrollError):
        validate_edition(edition)
    reopen_edition(edition)
    assert edition.status == EditionStatus.DRAFT and edition.validated_at is None

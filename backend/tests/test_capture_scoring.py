"""E-05-T07 — confidence scoring per field (source quality + parser certainty + cross-check
subtotal + tax = total).

Acceptance: inconsistent totals lower the confidence (subtotal, taxes, tax total and total drop to
Low and the item notes the mismatch). Also: agreeing totals lift the amounts to High, a missing
amount is worked out (Medium), poor OCR lowers a field, a text layer keeps the parser's
certainty, an ambiguous date and a BN whose check digit fails are not High, and the stored item
keeps the check for the review screen.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.capture import pipeline, providers
from numo9.capture.analysis import analyse
from numo9.capture.models import band
from numo9.capture.providers.base import Box, Candidate, ExtractionResult, Word
from numo9.capture.providers.fixture import FixtureProvider
from numo9.capture.scoring import source_score
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document, result_of

HEAD = ("Staples Canada ULC", "GST/HST No: 123456782RT0001", "Invoice # 4821", "Date 2026-11-14")


def bands(proposal: Any) -> dict[str, str]:
    return {name: band(c.confidence) for name, c in proposal.fields.items()}


def test_inconsistent_totals_lower_confidence() -> None:
    good = analyse(result_of(*HEAD, "Subtotal $50.00", "HST 13% $6.50", "TOTAL $56.50"))
    bad = analyse(result_of(*HEAD, "Subtotal $50.00", "HST 13% $6.50", "TOTAL $57.50"))
    for name in ("subtotal", "hst", "tax_total", "total"):
        assert bad.fields[name].confidence < good.fields[name].confidence
        assert bands(bad)[name] == "low"
        assert bands(good)[name] == "high"
    assert "totals_mismatch" in bad.notes
    assert bad.extra["checks"] == {
        "totals": "mismatch",
        "subtotal": "50.00",
        "tax_total": "6.50",
        "total": "57.50",
        "sum": "56.50",
    }
    assert good.extra["checks"] == {"totals": "ok"}
    # fields the check doesn't cover keep their score
    assert bad.fields["invoice_number"].confidence == good.fields["invoice_number"].confidence


def test_agreeing_amounts_are_high_even_from_mediocre_ocr() -> None:
    proposal = analyse(
        result_of(*HEAD, "Subtotal 50.00", "GST 5% 2.50", "Total 52.50", quality=0.6, source="ocr")
    )
    assert {bands(proposal)[n] for n in ("subtotal", "gst", "total")} == {"high"}


def test_a_missing_amount_is_worked_out() -> None:
    proposal = analyse(result_of(*HEAD, "HST 13% $6.50", "TOTAL $56.50"))
    assert proposal.value("subtotal") == "50.00"
    assert bands(proposal)["subtotal"] == "medium"
    assert proposal.extra["sources"]["subtotal"] == "derived"
    assert proposal.extra["checks"] == {"totals": "incomplete"}
    proposal = analyse(result_of(*HEAD, "Subtotal $50.00", "HST 13% $6.50"))
    assert proposal.value("total") == "56.50"


def test_source_quality_times_certainty() -> None:
    assert source_score(0.95, 1.0) == pytest.approx(0.95)
    assert band(source_score(0.95, 0.95)) == "high"
    assert band(source_score(0.95, 0.5)) == "medium"
    assert band(source_score(0.9, 0.0)) == "low"


def test_a_poorly_read_line_lowers_its_field() -> None:
    def word(text: str, x: float, y: float, conf: float) -> Word:
        return Word(text, Box(1, x, y, x + 0.1, y + 0.02), conf)

    words = [
        word("Invoice", 0.1, 0.1, 0.96),
        word("#", 0.25, 0.1, 0.96),
        word("4821", 0.3, 0.1, 0.96),
        word("Date", 0.1, 0.2, 0.3),
        word("2026-11-14", 0.3, 0.2, 0.3),
    ]
    proposal = analyse(ExtractionResult("fixture", "ocr", 0.6, words=words))
    assert bands(proposal)["invoice_number"] == "high"
    assert bands(proposal)["date"] == "medium"


def test_ambiguous_dates_and_bad_check_digits_are_not_high() -> None:
    proposal = analyse(result_of("Staples", "GST No: 123456789RT0001", "Date 05/11/2026"))
    assert bands(proposal)["supplier_bn"] == "low"
    assert bands(proposal)["date"] == "low"


def test_a_provider_named_field_is_scored_too() -> None:
    result = result_of(*HEAD, "Subtotal $50.00", "HST 13% $6.50")
    result.fields["total"] = Candidate("total", "60.00", 0.99, Box(1, 0.1, 0.5, 0.3, 0.52))
    proposal = analyse(result)
    assert proposal.value("total") == "60.00" and bands(proposal)["total"] == "low"


@pytest.mark.django_db
def test_the_item_keeps_scores_and_the_check(s3: str, settings: Any) -> None:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    data = b"%PDF-1.4 mismatch"
    provider.prepare(data, result_of(*HEAD, "Subtotal $50.00", "HST 13% $6.50", "TOTAL $57.50"))
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    item = document(org, "m.pdf", data, store=True)
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
        fields = job.field_map()
    provider.reset()
    assert fields["total"].band == "low" and fields["invoice_number"].band == "high"
    assert job.raw_result["checks"]["totals"] == "mismatch"
    assert "totals_mismatch" in job.notes
    assert job.min_confidence == min(f.confidence for f in fields.values()) < Decimal("0.6")

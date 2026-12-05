"""K-06-T07 — draft watermark and published freeze.

Acceptance: the published PDF is unchanged after new postings. Also: a draft carries "Draft — not
for distribution" on every page, the published PDF none; publishing renders the stored snapshot
(a posting made between generating and publishing never shows); a published run is frozen (no
second publish, no change, no delete); only a succeeded run with a legal name can be published.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
from typing import Any

import pypdf
import pytest

from numo9.files import storage
from numo9.ledger.services import post_journal
from numo9.packs.generator import generate
from numo9.packs.models import PackFrozen, PackRun
from numo9.packs.publishing import PublishRefused, publish
from numo9.tenancy.context import org_context
from tests.assurance_helpers import refined
from tests.journal_helpers import pay
from tests.pack_helpers import definition, set_legal_name

pytestmark = pytest.mark.django_db
SECTIONS = [{"key": "report", "options": {"report": "profit_and_loss"}}, {"key": "kpis"}]


@pytest.fixture
def books() -> dict[str, Any]:
    books = refined(registration=False, conversion=False)
    set_legal_name(books["org"])
    return books


def new_run(books: dict[str, Any], name: str = "Year-end pack") -> PackRun:
    org = books["org"]
    with org_context(org):
        pack = definition(org, name, sections=SECTIONS)
        run: PackRun = PackRun.objects.create(
            organisation=org,
            definition=pack,
            params={"date_from": "2026-01-01", "date_to": "2026-12-31", "book": "accounting"},
            sections=pack.sections,
            options=pack.options,
        )
    return generate(run)


def read(run: PackRun) -> bytes:
    with storage.open_object(run.file_key) as handle:
        data: bytes = handle.read()
    return data


def pages(pdf: bytes) -> list[str]:
    return [page.extract_text() for page in pypdf.PdfReader(io.BytesIO(pdf)).pages]


def test_draft_watermark_then_published_frozen_after_new_postings(
    books: dict[str, Any], s3: str
) -> None:
    run = new_run(books)
    draft = read(run)
    assert all("Draft — not for distribution" in text for text in pages(draft))
    # a posting between generating and publishing never reaches the pack
    acc = books["accounts"]
    with org_context(books["org"]):
        post_journal(pay(acc["5920"], acc["1000"], "1000.00", dt.date(2026, 7, 1)))
    published = publish(run)
    pdf = read(published)
    assert published.state == "published" and published.published_at is not None
    assert published.file_key != "" and hashlib.sha256(pdf).hexdigest() == published.sha256
    text = "\n".join(pages(pdf))
    assert "Draft — not for distribution" not in text
    assert "994.17" in text and "1,994.17" not in text
    digest = published.sha256
    # later postings: the published file and run never change
    with org_context(books["org"]):
        post_journal(pay(acc["5515"], acc["1000"], "50.00", dt.date(2026, 8, 1)))
        again = PackRun.objects.get(pk=run.pk)
    assert again.sha256 == digest and hashlib.sha256(read(again)).hexdigest() == digest
    with pytest.raises(PackFrozen):
        publish(again)
    again.options = {"cover": False}
    with org_context(books["org"]), pytest.raises(PackFrozen):
        again.save()
    with org_context(books["org"]), pytest.raises(PackFrozen):
        again.delete()


def test_only_a_ready_run_with_a_legal_name(books: dict[str, Any], s3: str) -> None:
    run = new_run(books)
    set_legal_name(books["org"], "")
    with pytest.raises(PublishRefused) as refused:
        publish(run)
    assert refused.value.code == "packs.legal_name_required"
    failed = new_run(books, "Second pack")  # legal name missing: the run failed
    assert failed.status == "failed"
    set_legal_name(books["org"])
    with pytest.raises(PublishRefused) as not_ready:
        publish(failed)
    assert not_ready.value.code == "packs.run.not_ready"

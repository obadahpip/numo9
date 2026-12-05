"""K-06-T06 — the pack generator (async job, WeasyPrint, parallel section rendering).

Acceptance: a pack of the standard sections is generated in < 10 s on the fixture (teardown books).
Also: Generate creates a queued run and starts one background job (never twice for a run); the
job renders every section in the definition's order into the run's content, one Letter PDF with
cover, contents and sections, stored with its size, SHA-256 and pages, the snapshot time and
ledger version; the period from the definition's preset or the given dates; a missing legal name
or a missing engagement template fails the run with the reason; parallel rendering keeps the
order and falls back to one snapshot when the ledger changed meanwhile.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import threading
import time
from typing import Any

import pypdf
import pytest

from numo9.files import storage
from numo9.packs import generator
from numo9.packs.generator import (
    JOB,
    collect,
    generate,
    generate_pack_job,
    resolve_params,
    start_generation,
)
from numo9.packs.models import PackRun, RunStatus
from numo9.packs.sections import (
    SectionContent,
    SectionContext,
    SectionType,
    register_section,
    registry,
)
from numo9.packs.template_models import EngagementTemplate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Practice, PracticeAssignment
from tests.assurance_helpers import refined
from tests.job_helpers import deliver
from tests.pack_helpers import STANDARD_SECTIONS, definition, set_legal_name

pytestmark = pytest.mark.django_db
ENGAGEMENT = {
    "key": "engagement_report",
    "options": {"type": "compilation", "signing_accountant": "Sam Patel, CPA"},
}


@pytest.fixture
def books() -> dict[str, Any]:
    books = refined(registration=False, conversion=False)
    set_legal_name(books["org"])
    practice = Practice.objects.create(name="North Star CPA")
    PracticeAssignment.objects.create(practice=practice, organisation=books["org"])
    return books


def pdf_text(pdf: bytes) -> str:
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(pdf)).pages)


def test_generate_job_renders_and_stores_the_pack(
    books: dict[str, Any], s3: str, sent: list[dict[str, Any]]
) -> None:
    org = books["org"]
    with org_context(org):
        pack = definition(org, sections=[ENGAGEMENT, *STANDARD_SECTIONS])
        run = start_generation(pack, date_from=dt.date(2026, 1, 1), date_to=dt.date(2026, 12, 31))
    assert run.status == RunStatus.QUEUED and run.job_run is not None
    assert run.params == {"date_from": "2026-01-01", "date_to": "2026-12-31", "book": "accounting"}
    messages = [m for m in sent if m["task"] == JOB]
    assert len(messages) == 1 and messages[0]["kwargs"]["run"] == str(run.public_id)
    result = deliver(generate_pack_job, messages[0])
    assert result["status"] == "succeeded"
    with org_context(org):
        run.refresh_from_db()
    assert run.status == RunStatus.SUCCEEDED and run.state == "draft"
    assert run.snapshot_at is not None and run.ledger_version
    content: Any = run.content
    assert [s["key"] for s in content["sections"]] == [s["key"] for s in run.sections]
    assert content["cover"]["legal_name"] == "Refined Interiors Inc."
    assert content["cover"]["practice_name"] == "North Star CPA"
    with storage.open_object(run.file_key) as handle:
        pdf = handle.read()
    assert hashlib.sha256(pdf).hexdigest() == run.sha256 and len(pdf) == run.file_size
    assert run.file_name == "year-end-pack-2026-12-31.pdf"
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == run.page_count
    assert len(reader.pages) >= 2 + len(run.sections)
    text = pdf_text(pdf)
    for title in ("Contents", "Compilation engagement report", "Key figures", "Results"):
        assert title in text
    assert "Draft — not for distribution" in text
    # a redelivered message after success does nothing again
    assert deliver(generate_pack_job, messages[0])["status"] == "succeeded"


def test_standard_pack_under_ten_seconds(books: dict[str, Any], s3: str) -> None:
    org = books["org"]
    with org_context(org):
        pack = definition(org, sections=[ENGAGEMENT, *STANDARD_SECTIONS])
        run = PackRun.objects.create(
            organisation=org,
            definition=pack,
            params=resolve_params(
                pack, date_from=dt.date(2026, 1, 1), date_to=dt.date(2026, 12, 31)
            ),
            sections=pack.sections,
            options=pack.options,
        )
    started = time.monotonic()
    done = generate(run)
    elapsed = time.monotonic() - started
    assert done.status == RunStatus.SUCCEEDED, done.error
    assert elapsed < 10, f"pack took {elapsed:.1f} s"
    assert done.duration_ms is not None and done.duration_ms < 10_000


def test_period_from_the_definition_preset(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        pack = definition(
            books["org"], default_params={"period": "this_financial_year", "book": "tax"}
        )
        params = resolve_params(pack, today=dt.date(2026, 10, 26))
    assert params == {"date_from": "2026-01-01", "date_to": "2026-12-31", "book": "tax"}
    with org_context(books["org"]), pytest.raises(ValueError):
        resolve_params(pack, date_from=dt.date(2026, 12, 31), date_to=dt.date(2026, 1, 1))


def _run(books: dict[str, Any], sections: list[dict[str, Any]]) -> PackRun:
    org = books["org"]
    with org_context(org):
        pack = definition(org, f"Pack {len(sections)}", sections=sections)
        run: PackRun = PackRun.objects.create(
            organisation=org,
            definition=pack,
            params={"date_from": "2026-01-01", "date_to": "2026-12-31", "book": "accounting"},
            sections=pack.sections,
            options=pack.options,
        )
    return run


def test_legal_name_required(books: dict[str, Any], s3: str) -> None:
    set_legal_name(books["org"], "")
    run = generate(_run(books, STANDARD_SECTIONS[:1]))
    assert (run.status, run.error_code) == (RunStatus.FAILED, "packs.legal_name_required")
    assert "legal name" in run.error and not run.file_key


def test_missing_engagement_template_fails_the_run(books: dict[str, Any], s3: str) -> None:
    EngagementTemplate.objects.filter(type="review").delete()
    run = generate(_run(books, [{"key": "engagement_report", "options": {"type": "review"}}]))
    assert (run.status, run.error_code) == (RunStatus.FAILED, "packs.section.no_template")


class _NotAtomic:
    in_atomic_block = False

    def close(self) -> None:
        pass


def test_parallel_rendering_keeps_the_order(books: dict[str, Any], monkeypatch: Any) -> None:
    threads: list[str] = []

    def slow(context: SectionContext) -> SectionContent:
        threads.append(threading.current_thread().name)
        time.sleep(0.2)
        return SectionContent("text", str(context.options["n"]), {"paragraphs": []})

    register_section(
        SectionType(key="slow", label="Slow", render=slow, options=(registry_option(),))
    )
    try:
        run = _run(books, [{"key": "slow", "options": {"n": str(i)}} for i in range(4)])
        monkeypatch.setattr(generator, "connection", _NotAtomic())
        monkeypatch.setattr("numo9.reports.cache.ledger_version", lambda organisation: "v1")
        started = time.monotonic()
        contents, version = collect(run)
        assert time.monotonic() - started < 0.7  # 4 × 0.2 s in parallel, not 0.8 s
        assert [c["title"] for c in contents] == ["0", "1", "2", "3"] and version == "v1"
        assert len(set(threads)) > 1
        # the ledger moved while the threads read it: collected again in one snapshot
        versions = iter(["v1", "v2", "v2", "v2"])
        monkeypatch.setattr(
            "numo9.reports.cache.ledger_version", lambda organisation: next(versions)
        )
        threads.clear()
        contents, version = collect(run)
        assert [c["title"] for c in contents] == ["0", "1", "2", "3"] and version == "v2"
        assert threads[-4:] == [threading.current_thread().name] * 4
    finally:
        registry.unregister("slow")


def registry_option() -> Any:
    from numo9.packs.sections import OptionSpec

    return OptionSpec("n", "text")

"""K-06-T11 — PDF snapshot tests of the management pack (Letter, 1 in margins).

Acceptance: snapshots stable. The pack is rendered from a fixed content (cover, contents, a report
table, key figures, an engagement letter, commentary) — what a run stores — so the text is
deterministic: the draft and the published PDFs' text are compared with snapshots in
tests/snapshots/ (``NUMO9_UPDATE_SNAPSHOTS=1`` rewrites them after a reviewed change). Every page
is Letter (612 × 792 pt); the body text lies inside the 1 in margins (72 pt) — only the footer
(“Prepared with Numo9”, “Page n of m”) sits in the bottom margin, as on every Numo9 document; the
draft watermark is on every page and the published PDF has none; rendering twice gives the same
text.
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path
from typing import Any

import pypdf
import pytest

from numo9.documents.pdf import LETTER_POINTS
from numo9.packs.rendering import render_pack_pdf

SNAPSHOTS = Path(__file__).parent / "snapshots"
MARGIN = 72.0
OPTIONS = {
    "cover": True,
    "contents": True,
    "title": "Year-end pack 2026",
    "subtitle": "For the board",
    "branding": "practice",
}

CONTENT: dict[str, Any] = {
    "language": "en-ca",
    "cover": {
        "title": "Year-end pack 2026",
        "subtitle": "For the board",
        "legal_name": "Refined Interiors Inc.",
        "display_name": "REFINED Interiors",
        "period_label": "1 January 2026 to 31 December 2026",
        "book_label": "Accounting book",
        "practice_name": "North Star CPA",
    },
    "sections": [
        {
            "id": "a",
            "key": "engagement_report",
            "kind": "letter",
            "title": "Compilation engagement report (CSRS 4200)",
            "body": {
                "blocks": [
                    {"type": "heading", "text": "Compilation engagement report"},
                    {"type": "paragraph", "text": "To the management of Refined Interiors Inc."},
                    {"type": "heading", "text": "What we were asked to do"},
                    {
                        "type": "paragraph",
                        "text": "At the request of management, North Star CPA assembled the "
                        "accompanying financial information.",
                    },
                    {
                        "type": "signature",
                        "text": "North Star CPA\nSam Patel, CPA\n15 February 2027",
                    },
                ],
                "unknown": [],
                "missing": [],
            },
        },
        {
            "id": "b",
            "key": "report",
            "kind": "report",
            "title": "Profit and loss",
            "body": {
                "header": {
                    "period_label": "1 Jan 2026 to 31 Dec 2026",
                    "book_label": "Accounting book",
                },
                "columns": [{"key": "p0", "label": "2026"}],
                "rows": [
                    {
                        "key": "s",
                        "label": "Operating expenses",
                        "kind": "section",
                        "level": 0,
                        "values": [None],
                    },
                    {
                        "key": "account:5515",
                        "label": "5515 · Advertising & Promotions",
                        "kind": "row",
                        "level": 1,
                        "values": ["117.22"],
                    },
                    {
                        "key": "account:5590",
                        "label": "5590 · Business Fees & Licenses",
                        "kind": "row",
                        "level": 1,
                        "values": ["300.00"],
                    },
                    {
                        "key": "account:5920",
                        "label": "5920 · Travel",
                        "kind": "row",
                        "level": 1,
                        "values": ["576.95"],
                    },
                ],
                "totals": [
                    {
                        "key": "net_income",
                        "label": "Net income",
                        "kind": "total",
                        "level": 0,
                        "values": ["-994.17"],
                    }
                ],
            },
        },
        {
            "id": "c",
            "key": "kpis",
            "kind": "metrics",
            "title": "Key figures",
            "body": {
                "metrics": [
                    {"label": "Expenses", "value": "994.17", "format": "money"},
                    {"label": "Current ratio", "value": "1.25", "format": "ratio"},
                    {"label": "Cash and bank", "value": None, "format": "money"},
                ]
            },
        },
        {
            "id": "d",
            "key": "commentary",
            "kind": "text",
            "title": "Results",
            "body": {
                "paragraphs": [
                    "Travel to the trade show was the year's main cost.",
                    "Next year: fund petty cash.",
                ]
            },
        },
    ],
}


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text.replace("\xa0", " "))


def text_of(pdf: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    return "\n".join(page.extract_text() for page in reader.pages)


def positions(pdf: bytes) -> list[tuple[int, float, float, str]]:
    """(page, x, y, text) of every text run, in PDF points from the bottom-left corner."""
    found: list[tuple[int, float, float, str]] = []
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    for number, page in enumerate(reader.pages, start=1):

        def visit(text: str, cm: Any, tm: Any, font: Any, size: Any, n: int = number) -> None:
            if text.strip():
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                found.append((n, x, y, text.strip()))

        page.extract_text(visitor_text=visit)
    return found


def check_snapshot(name: str, text: str) -> None:
    path = SNAPSHOTS / name
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not path.exists():
        path.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def draft() -> bytes:
    return render_pack_pdf(CONTENT, OPTIONS, draft=True)


@pytest.fixture(scope="module")
def published() -> bytes:
    return render_pack_pdf(CONTENT, OPTIONS, draft=False)


def test_letter_pages(draft: bytes, published: bytes) -> None:
    for pdf in (draft, published):
        reader = pypdf.PdfReader(io.BytesIO(pdf))
        assert len(reader.pages) == 6  # cover, contents, four sections
        for page in reader.pages:
            assert (float(page.mediabox.width), float(page.mediabox.height)) == LETTER_POINTS


def test_body_text_inside_one_inch_margins(published: bytes) -> None:
    width, height = LETTER_POINTS
    body = [(p, x, y, t) for p, x, y, t in positions(published) if y > MARGIN]
    assert body, "no text found"
    outside = [
        (p, round(x), round(y), t)
        for p, x, y, t in body
        if x < MARGIN - 0.5 or x > width - MARGIN or y > height - MARGIN + 0.5
    ]
    assert outside == []
    footer = [t for _p, _x, y, t in positions(published) if y <= MARGIN]
    assert footer and all("Numo9" in t or "Page" in t for t in footer)


def test_watermark_on_every_draft_page_only(draft: bytes, published: bytes) -> None:
    reader = pypdf.PdfReader(io.BytesIO(draft))
    assert all("Draft — not for distribution" in page.extract_text() for page in reader.pages)
    assert "Draft — not for distribution" not in text_of(published)


def test_draft_snapshot(draft: bytes) -> None:
    text = text_of(draft)
    for expected in (
        "Year-end pack 2026",
        "Prepared by North Star CPA",
        "Contents",
        "1.25",
        "$994.17",
        "-$994.17",
    ):
        assert expected in text, expected
    check_snapshot("packs_draft_pdf.txt", text)


def test_published_snapshot_and_stable(published: bytes) -> None:
    text = text_of(published)
    check_snapshot("packs_published_pdf.txt", text)
    assert squeezed(text_of(render_pack_pdf(CONTENT, OPTIONS, draft=False))) == squeezed(text)

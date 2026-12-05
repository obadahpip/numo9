"""K-06-T04 — Numo9's own wording for Compilation (CSRS 4200), Notice to reader (legacy) and
Review engagement report.

Acceptance (Review): the wording is published as Numo9 v1 and marked pending client review; no
third-party text. Checked here: the seed migration published the three texts (en-ca, Numo9 v1,
pending client review); they use only the documented placeholders; the documentation page shows
exactly the same texts; and none of the well-known phrasings of published illustrative reports
appears (a guard, not a proof — the texts were written from scratch).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from numo9.packs.template_models import EngagementTemplate
from numo9.packs.wording import NUMO9_V1

pytestmark = pytest.mark.django_db
DOC = Path(__file__).resolve().parents[2] / "docs" / "reference" / "engagement-report-wording.md"
ALLOWED = {
    "legal_name",
    "period_start",
    "period_end",
    "practice_name",
    "signing_accountant",
    "report_date",
    "framework",
}
#: Phrasings of published illustrative reports Numo9's wording must not reuse.
FORBIDDEN = (
    "on the basis of information provided by management, we have compiled",
    "on the basis of information provided by management, i have compiled",
    "readers are cautioned that",
    "nothing has come to our attention that causes us to believe",
    "we have reviewed the accompanying financial statements",
    "management is responsible for the accompanying financial information",
    "a review of financial statements in accordance with canadian generally accepted standards "
    "for review engagements is a limited assurance engagement",
)


def test_seeded_as_numo9_v1_pending_client_review() -> None:
    rows = {
        t.type: t
        for t in EngagementTemplate.objects.filter(scope="numo9", version=1, language="en-ca")
    }
    assert set(rows) == {"compilation", "ntr", "review"}
    for kind, name, body in NUMO9_V1:
        row = rows[kind]
        assert (row.name, row.body, row.language) == (name, body, "en-ca")
        assert (row.status, row.review_status) == ("published", "pending_client_review")
        assert row.practice_id is None


@pytest.mark.parametrize(("kind", "name", "body"), NUMO9_V1)
def test_only_documented_placeholders(kind: str, name: str, body: str) -> None:
    used = set(re.findall(r"\{\{\s*([a-z_]+)\s*\}\}", body))
    assert used <= ALLOWED
    assert {"legal_name", "period_end", "practice_name", "report_date"} <= used
    assert "(CSRS) 4200" in body or kind != "compilation"
    assert "CSRE 2400" in body or kind != "review"


def test_documentation_shows_the_same_texts() -> None:
    page = DOC.read_text(encoding="utf-8")
    for _kind, _name, body in NUMO9_V1:
        assert f"```text\n{body}\n```" in page
    assert "pending client review" in page


@pytest.mark.parametrize(("kind", "name", "body"), NUMO9_V1)
def test_no_third_party_phrasing(kind: str, name: str, body: str) -> None:
    flat = " ".join(body.lower().split())
    assert not [phrase for phrase in FORBIDDEN if phrase in flat]

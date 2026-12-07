"""X-02-T45 — template editor: EN/FR preview side by side with Canadian sample data (Montréal
French contact, Toronto English contact).

Checked: the Toronto sample prints in English with HST (ON), and the Montréal sample in French
with TPS/TVQ and the QST number. Both are Letter pages through the real templates, and the
preview never shows non-Canadian sample data (gap-43: Canadian provinces and postal codes, CAD,
no US states or ZIP codes). The issuer is the organisation's legal name. The API serves the
PDF per kind and sample, refuses an unknown one, and needs the document view permission.
"""

from __future__ import annotations

import io
import re
from typing import Any

import pypdf
import pytest
from django.test import Client

from numo9.documents.pdf import LETTER_POINTS
from numo9.documents.template_preview import KINDS, render_sample
from tests.fr_pdf_helpers import pdf_text
from tests.journal_helpers import people
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db
NOT_CANADIAN = re.compile(r"\b(USD|NZD|GBP|ZIP|[A-Z]{2} \d{5}|New Zealand|Auckland|London)\b")
POSTAL = re.compile(r"[A-Z]\d[A-Z] ?\d[A-Z]\d")


@pytest.mark.parametrize("kind", KINDS)
def test_side_by_side_samples(kind: str) -> None:
    english = render_sample(kind, "toronto")
    french = render_sample(kind, "montreal")
    for pdf in (english, french):
        reader = pypdf.PdfReader(io.BytesIO(pdf))
        assert all(
            (float(p.mediabox.width), float(p.mediabox.height)) == LETTER_POINTS
            for p in reader.pages
        )
    en, fr = pdf_text(english), pdf_text(french)
    assert "Toronto ON" in en and "Montréal QC" in fr
    assert "Maple Leaf Supply Ltd." in en and "Café Saint-Laurent inc." in fr
    for text in (en, fr):
        assert not NOT_CANADIAN.search(text), text
        assert POSTAL.search(text)
    if kind == "invoice":
        assert "Invoice" in en and "HST" in en and "$" in en
        assert "Facture" in fr and "TPS 5 %" in fr and "TVQ 9,975 %" in fr
        assert "1234567890TQ0001" in fr.replace(" ", "")
        assert "Tenue de livres" in fr
    else:
        assert "Statement" in en and "État de compte" in fr


def test_api_serves_each_sample_with_the_org_legal_name() -> None:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    books = sales_books("Érablière St-Joseph inc.")
    org = books["org"]
    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = "Érablière St-Joseph inc."
        settings.save()
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/documents/templates/preview"
    response = client.get(f"{base}?kind=invoice&sample=montreal")
    assert response.status_code == 200, response.content[:200]
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Language"] == "fr-ca"
    assert "Érablière St-Joseph inc." in pdf_text(response.content)
    assert client.get(f"{base}?kind=invoice&sample=auckland").status_code == 404
    stranger: Any = Client()
    assert stranger.get(f"{base}?kind=invoice&sample=toronto").status_code in (401, 403)

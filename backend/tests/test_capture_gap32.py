"""E-05-T21 — gap-32 on the API (xero_teardown §5.7: Xero's documents have no period tagging and its
extraction shows no confidence). A receipt emailed to the inbox and read gives a capture item whose
**every field carries its confidence** (score, band, region) and whose **file is tagged with its
period and tax year** from the document's date. Browser half: frontend/e2e/gap-32.spec.ts
(@gap-32)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.files.models import Document
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import read_item
from tests.files_helpers import owner_of

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-32"), pytest.mark.usefixtures("s3")]


def test_gap32_every_field_has_its_confidence_and_the_file_its_period(settings: Any) -> None:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(owner_of(org))
    job = read_item(
        org,
        "Bureau en Gros",
        "No de facture A35916",
        "Date 14 novembre 2026",
        "Sous-total 100,00 $",
        "TPS 5 % 5,00 $",
        "TVQ 9,975 % 9,98 $",
        "TOTAL 114,98 $",
    )
    base = f"/api/v1/o/{org.public_id}/capture/items"
    detail = client.get(f"{base}/{job.public_id}").json()
    assert len(detail["fields"]) >= 8
    for field in detail["fields"]:
        assert 0 <= float(field["confidence"]) <= 1, field
        assert field["band"] in ("high", "medium", "low"), field
    by_name = {f["name"]: f for f in detail["fields"]}
    assert by_name["total"]["band"] == "high" and by_name["total"]["bbox"] is not None
    assert by_name["invoice_number"]["value"] == "A35916"
    row = client.get(base).json()["results"][0]
    assert row["min_confidence"] is not None and row["band"] in ("high", "medium", "low")
    assert sum(row["counts"].values()) == len(detail["fields"])
    # the period tag, on the file itself (A-06 tags) and in the documents inbox's filter
    assert (detail["document"]["period"], detail["document"]["tax_year"]) == ("2026-11", 2026)
    with org_context(org):
        tagged = Document.objects.get(pk=job.document_id)
    assert (tagged.period, tagged.tax_year) == ("2026-11", 2026)
    found = client.get(f"/api/v1/o/{org.public_id}/files", {"period": "2026-11"}).json()
    assert [d["id"] for d in found["results"]] == [str(tagged.public_id)]

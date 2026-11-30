"""FN-01-T12 — the loan's contract documents (A-06 attachments) and the financed-asset placeholder.

Acceptance: a contract uploaded through A-06 is attached to the loan and visible on the loan
(documents list, count on the detail), also through the generic attachments API; detaching keeps
the document; the financed asset is a nullable placeholder refused while Fixed assets (I-01) isn't
installed.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.finance.assets import ASSET_MODEL, assets_available
from numo9.tenancy.models import Organisation
from tests.files_helpers import PDF, api, owner_of, upload
from tests.finance_helpers import car_loan, chart_org

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


@pytest.fixture
def org() -> Organisation:
    return chart_org()


@pytest.fixture
def client(org: Organisation) -> Any:
    return api(owner_of(org))


def test_contract_attached_and_visible(client: Any, org: Organisation) -> None:
    loan = car_loan(org)
    base = f"/api/v1/o/{org.public_id}/finance/loans/{loan.public_id}"
    contract = upload(client, org, "rbc-contract.pdf", PDF).json()
    attached = client.post(f"{base}/documents", {"document": contract["id"]}, format="json")
    assert attached.status_code == 201, attached.content
    assert attached.json()["record_type"] == "finance.Loan"
    listed = client.get(f"{base}/documents").json()["results"]
    assert [a["document"]["name"] for a in listed] == ["rbc-contract.pdf"]
    assert client.get(base).json()["documents_count"] == 1
    generic = client.get(
        f"/api/v1/o/{org.public_id}/files/attachments",
        {"record_type": "finance.Loan", "record_id": str(loan.public_id)},
    ).json()["results"]
    assert [a["id"] for a in generic] == [listed[0]["id"]]
    assert client.delete(f"{base}/documents/{listed[0]['id']}").status_code == 204
    assert client.get(f"{base}/documents").json()["results"] == []
    assert client.get(f"/api/v1/o/{org.public_id}/files/{contract['id']}").status_code == 200


def test_financed_asset_waits_for_fixed_assets(client: Any, org: Organisation) -> None:
    assert ASSET_MODEL == "assets.Asset" and not assets_available()
    loan = car_loan(org)
    base = f"/api/v1/o/{org.public_id}/finance/loans/{loan.public_id}"
    body = client.get(base).json()
    assert (body["financed_asset"], body["assets_available"]) == (None, False)
    refused = client.patch(
        base, {"financed_asset": "6f1c1d1e-0000-4000-8000-000000000001"}, format="json"
    )
    assert refused.status_code == 400
    assert refused.json()["financed_asset"][0].startswith("Fixed assets isn't set up yet")
    assert client.patch(base, {"financed_asset": None}, format="json").status_code == 200

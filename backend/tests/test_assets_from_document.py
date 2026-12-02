"""I-01-T12: "Create a fixed asset" from a document in the inbox — the file is attached to the
new draft asset, prefilled from the file (and from extractors, E-05, when registered)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets import from_document
from numo9.assets.from_document import create_from_document, name_from_file, prefill
from numo9.assets.models import AssetsError, AssetStatus
from numo9.files import storage
from numo9.files.actions import actions_for
from numo9.files.attachments import attachments_of
from numo9.files.models import Document, DocumentStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import default_type, org_with_chart

pytestmark = pytest.mark.django_db


def make(org: Organisation, name: str, status: str = DocumentStatus.CLEAN) -> Document:
    with org_context(org):
        item = Document(
            organisation=org,
            name=name,
            file_key=storage.new_key(org, name),
            mime="application/pdf",
            size=10,
            status=status,
        )
        item.save()
        return item


@pytest.fixture
def org() -> Organisation:
    return org_with_chart()


def test_file_is_attached_to_a_new_draft_asset(org: Organisation) -> None:
    document = make(org, "dell-latitude_7450 invoice.pdf")
    computers = default_type(org, "computer")
    asset = create_from_document(
        document, values={"asset_type": computers, "cost": "1899.00", "serial_number": "SN-77"}
    )
    assert asset.status == AssetStatus.DRAFT
    assert asset.name == "Dell latitude 7450 invoice"
    assert asset.asset_type == computers and asset.cost == Decimal("1899.00")
    assert asset.serial_number == "SN-77"
    assert asset.purchase_date == asset.in_service_date is not None
    assert asset.cca_class is not None and asset.cca_class.class_no == "50"
    with org_context(org):
        [link] = attachments_of("assets.FixedAsset", asset.public_id)
    assert link.document == document


def test_typed_values_win_and_the_first_type_is_the_default(org: Organisation) -> None:
    document = make(org, "scan_0001.pdf")
    asset = create_from_document(
        document, values={"name": "Forklift", "purchase_date": dt.date(2026, 5, 1)}
    )
    assert asset.name == "Forklift" and asset.purchase_date == dt.date(2026, 5, 1)
    with org_context(org):
        first = type(asset.asset_type).objects.order_by("name").first()
    assert asset.asset_type == first


@pytest.fixture
def extractor() -> Iterator[None]:
    def read(document: Any) -> dict[str, Any]:
        return {"cost": "640.00", "purchase_date": dt.date(2026, 3, 9), "ignored": "x"}

    from_document.register_prefill(read)
    yield
    from_document.PREFILLERS.remove(read)


@pytest.mark.usefixtures("extractor")
def test_extraction_prefills_when_available(org: Organisation) -> None:
    document = make(org, "receipt.pdf")
    values = prefill(document)
    assert values["cost"] == "640.00" and values["purchase_date"] == dt.date(2026, 3, 9)
    assert "ignored" not in values
    asset = create_from_document(document)
    assert asset.cost == Decimal("640.00")
    assert asset.in_service_date == dt.date(2026, 3, 9)


def test_document_must_be_clean_and_the_inbox_offers_the_action(org: Organisation) -> None:
    scanning = make(org, "new.pdf", DocumentStatus.SCANNING)
    with pytest.raises(AssetsError) as refused:
        create_from_document(scanning)
    assert refused.value.error_dict["document"][0].code == "assets.asset.document_not_clean"
    clean = make(org, "desk.pdf")
    with org_context(org):
        action = next(a for a in actions_for(clean) if a["key"] == "asset")
    assert action["available"] is True
    assert action["url"] == (
        f"/o/{org.public_id}/accounting/fixed-assets/new?document={clean.public_id}"
    )
    assert name_from_file("a.b.c.jpeg") == "A.b.c"

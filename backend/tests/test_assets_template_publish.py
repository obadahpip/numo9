"""I-04-T06: create a draft from the client's file, publish it after the self-test, and resolve
new assets' defaults — organisation version → practice version → seed, by tax year. Acceptance:
a furniture asset defaults to Class 8, declining balance 20 % after publishing."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.creation import apply_type_defaults
from numo9.assets.models import AssetType, FixedAsset, TemplateStatus
from numo9.assets.template_parser import parse_template
from numo9.assets.template_selftest import SelfTestFailed
from numo9.assets.template_validation import validate_template
from numo9.assets.templates import (
    TemplateRefused,
    create_draft,
    publish,
    resolve,
    tax_year_of,
)
from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Practice, PracticeAssignment

from .asset_helpers import org_with_chart
from .depreciation_helpers import registered_asset
from .purchase_helpers import member
from .template_helpers import FURNITURE_EXAMPLE, classes_bytes, example_bytes, version

pytestmark = pytest.mark.django_db
D = Decimal
WRONG_EXAMPLE = (
    "Category,Cost,In-service date,Fiscal year end,Fiscal year,Amortization,Closing NBV\r\n"
    "furniture,10000,2026-07-01,12-31,2026,1000.00,9000.00\r\n"
    ",,,,2027,1850.00,7150.00\r\n"
)


@pytest.fixture
def org() -> Any:
    return org_with_chart()


def furniture(org: Any) -> AssetType:
    return AssetType._base_manager.get(organisation=org, template_key="furniture")


def new_asset(org: Any, kind: AssetType | None = None, day: str = "2026-07-01") -> FixedAsset:
    with org_context(org):
        asset = FixedAsset(
            organisation=org,
            name="Boardroom table",
            asset_type=kind or furniture(org),
            in_service_date=dt.date.fromisoformat(day),
            cost=D("10000.00"),
        )
        apply_type_defaults(asset)
        return asset


def draft_from_file(org: Any, *, example: bytes | None = None, practice: Any = None) -> Any:
    parsed = parse_template(
        classes_bytes(), "client_furniture_classes.csv", example_data=example or example_bytes()
    )
    report = validate_template(parsed, 2026)
    owner = {"practice": practice} if practice is not None else {"organisation": org}
    with org_context(org):
        return create_draft(parsed, report, tax_year=2026, **owner)


def test_client_furniture_template_published_furniture_defaults_to_class_8_db_20(org: Any) -> None:
    seed = new_asset(org)
    assert seed.cca_class is not None and seed.cca_class.class_no == "8"
    assert (seed.book_method, seed.useful_life_months) == ("sl", 120)
    draft = draft_from_file(org)
    assert draft.status == TemplateStatus.DRAFT and draft.rows.count() == 6
    assert draft.self_test["status"] == "passed"
    assert draft.mapping["classes"]["Asset category"] == "category"
    assert new_asset(org).book_method == "sl"  # a draft applies to nothing
    with org_context(org):
        published = publish(draft)
    assert published.status == TemplateStatus.PUBLISHED and published.published_at
    asset = new_asset(org)
    assert asset.book_method == "db" and asset.book_rate == D("20.00")
    assert asset.useful_life_months is None and asset.convention == "full_month"
    assert asset.cca_class is not None and asset.cca_class.class_no == "8"
    assert asset.half_year_rule is True
    leasehold = new_asset(
        org, AssetType._base_manager.get(organisation=org, template_key="leasehold")
    )
    assert (leasehold.book_method, leasehold.useful_life_months) == ("sl", 60)
    assert leasehold.cca_class is not None and leasehold.cca_class.class_no == "13"
    assert leasehold.half_year_rule is False
    with org_context(org):
        actions = set(
            AuditEvent.objects.filter(object_type="assets.TemplateVersion").values_list(
                "action", flat=True
            )
        )
    assert actions == {"assets.template_version.created", "assets.template_version.published"}


def test_explicit_values_win_and_existing_assets_are_untouched(org: Any) -> None:
    existing = registered_asset(org, furniture(org), useful_life_months=84)
    with org_context(org):
        publish(draft_from_file(org))
        asset = FixedAsset(
            organisation=org,
            name="Desk",
            asset_type=furniture(org),
            in_service_date=dt.date(2026, 8, 1),
            book_method="sl",
            useful_life_months=36,
        )
        apply_type_defaults(asset, explicit=frozenset({"book_method", "useful_life_months"}))
    assert (asset.book_method, asset.useful_life_months, asset.book_rate) == ("sl", 36, None)
    existing.refresh_from_db()
    assert (existing.book_method, existing.useful_life_months) == ("sl", 84)


def test_mismatching_example_blocks_publish_with_the_diff(org: Any) -> None:
    draft = draft_from_file(org, example=WRONG_EXAMPLE.encode())
    assert draft.self_test["status"] == "failed"
    with org_context(org), pytest.raises(SelfTestFailed) as caught:
        publish(draft)
    assert caught.value.result.lines[1].computed_charge == D("1800.00")
    draft.refresh_from_db()
    assert draft.status == TemplateStatus.DRAFT
    assert new_asset(org).book_method == "sl"


def test_publish_refuses_a_published_version_and_an_invalid_file(org: Any) -> None:
    with org_context(org):
        published = publish(draft_from_file(org))
        with pytest.raises(TemplateRefused) as caught:
            publish(published)
    assert caught.value.code == "assets.templates.not_draft"
    parsed = parse_template(b"Category,Book method,CCA class\r\nFurniture,DB,99\r\n", "t.csv")
    with org_context(org), pytest.raises(TemplateRefused) as refused:
        create_draft(parsed, validate_template(parsed, 2026), tax_year=2026, organisation=org)
    assert refused.value.code == "assets.templates.invalid_file"


def test_second_publish_for_the_year_supersedes_the_first(org: Any) -> None:
    first = version(org, 2026)
    thirty = {
        **FURNITURE_EXAMPLE,
        "years": [{"year": 2026, "charge": "1500.00", "closing_nbv": "8500.00"}],
    }
    second = version(org, 2026, rows=(("furniture", "db", "30", None, "8"),), example=thirty)
    with org_context(org):
        publish(first)
        publish(second)
    first.refresh_from_db()
    assert first.status == TemplateStatus.SUPERSEDED and first.superseded_at
    assert new_asset(org).book_rate == D("30.00")


def test_resolution_order_and_tax_years(org: Any) -> None:
    practice = Practice.objects.create(name="North Star CPA")
    PracticeAssignment.objects.create(practice=practice, organisation=org)
    other = Practice.objects.create(name="Unassigned CPA")
    version(other, 2026, rows=(("furniture", "db", "45", None, "8"),), published=True)
    assert new_asset(org).book_method == "sl"  # a practice not serving the org: seed
    version(
        practice,
        2025,
        rows=(("furniture", "db", "25", None, "8"), ("vehicles", "db", "30", None, "10")),
        published=True,
    )
    assert new_asset(org).book_rate == D("25.00")  # the 2025 practice version applies in 2026
    assert new_asset(org, day="2024-06-01").book_method == "sl"  # nothing for 2024: seed
    version(org, 2027, rows=(("furniture", "db", "35", None, "8"),), published=True)
    assert new_asset(org).book_rate == D("25.00")  # the org's 2027 version isn't for 2026
    assert new_asset(org, day="2027-02-01").book_rate == D("35.00")  # org beats practice
    vehicles = AssetType._base_manager.get(organisation=org, template_key="vehicles")
    found = resolve(org, vehicles, dt.date(2027, 2, 1))
    assert found is not None and found.level == "practice"  # category falls through
    assert found.row.rate == D("30.00")


def test_tax_year_follows_the_fiscal_year_end(org: Any) -> None:
    from numo9.orgsettings.service import get_settings

    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 3, 31
        settings.save()
    assert tax_year_of(org, dt.date(2026, 5, 1)) == 2027
    assert tax_year_of(org, dt.date(2026, 3, 31)) == 2026
    version(org, 2027, rows=(("furniture", "db", "20", None, "8"),), published=True)
    assert new_asset(org, day="2026-05-01").book_method == "db"
    assert new_asset(org, day="2026-03-01").book_method == "sl"


def test_asset_types_api_tells_the_form_what_a_new_asset_starts_with(org: Any) -> None:
    client = APIClient()
    client.force_authenticate(member(org, "owner@maple.ca", "owner"))
    url = f"/api/v1/o/{org.public_id}/asset-types"
    before = {t["template_key"]: t["starting"] for t in client.get(url).data["results"]}
    assert before["furniture"] is None
    published = version(org, dt.date.today().year, published=True, example=FURNITURE_EXAMPLE)
    after = {t["template_key"]: t for t in client.get(url).data["results"]}
    starting = after["furniture"]["starting"]
    assert starting["book_method"] == "db" and starting["book_rate"] == "20.00"
    assert starting["cca_class_no"] == "8" and starting["template"]["level"] == "organisation"
    assert starting["template"]["id"] == str(published.public_id)
    assert after["computer"]["starting"] is None

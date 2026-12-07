"""P-06-T04 — ProviderRegistry (by key, per-organisation config, feature flag) and
TaxPaymentRouteConfig. Acceptance: the organisation's config resolves its provider."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.platform.models import FeatureFlag
from numo9.taxproviders.interface import ProviderUnavailable, resolve_route
from numo9.taxproviders.models import TaxPaymentRouteConfig, TaxProviderError
from numo9.taxproviders.registry import registry
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.loan_posting_helpers import chequing
from tests.taxprovider_helpers import FakeProvider, org, route

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    registry.register(FakeProvider)
    yield
    registry.unregister("fake")


def codes(error: TaxProviderError) -> set[str]:
    return {e.code for errors in error.error_dict.values() for e in errors if e.code}


def test_migration_and_rls() -> None:
    assert rls_flags("taxproviders_taxpaymentrouteconfig") == (True, True)


def test_no_config_is_assisted_only() -> None:
    resolution = resolve_route(org())
    assert (resolution.route, resolution.provider, resolution.provider_key) == (
        "assisted_only",
        None,
        "",
    )


def test_org_config_resolves_its_provider() -> None:
    a, b = org("A Co.", chart=True), org("B Co.")
    bank = chequing(a)
    route(a, "provider", "fake", source_account=bank)
    resolution = resolve_route(a)
    assert isinstance(resolution.provider, FakeProvider)
    assert (resolution.route, resolution.provider_key, resolution.source_account_id) == (
        "provider",
        "fake",
        bank.pk,
    )
    assert resolve_route(b).provider is None  # another organisation's config never applies
    with org_context(a):
        assert AuditEvent.objects.filter(action__startswith="taxproviders.").exists()


def test_bank_file_route_uses_the_bank_file_key_and_clears_provider() -> None:
    a = org()
    config = route(a, "bank_file", "fake")
    assert (config.provider_key, config.effective_provider_key) == ("", "bank_file")
    resolution = resolve_route(a)  # the bank-file adapter (P-06-T11)
    assert (resolution.route, resolution.provider_key) == ("bank_file", "bank_file")
    assert type(resolution.provider).__name__ == "BankBillPaymentFileProvider"
    registry.unregister("bank_file")
    try:
        with pytest.raises(ProviderUnavailable) as error:
            resolve_route(a)
        assert error.value.code == "taxproviders.provider_unknown"
    finally:
        from numo9.taxproviders.adapters.bank_file import BankBillPaymentFileProvider

        registry.register(BankBillPaymentFileProvider, route="bank_file")


def test_flagged_provider_needs_the_flag_for_the_organisation() -> None:
    a, b = org("A Co."), org("B Co.")
    registry.register(FakeProvider, flag="taxpayments.fake_flag")
    route(a, "provider", "fake")
    route(b, "provider", "fake")
    with pytest.raises(ProviderUnavailable) as error:
        resolve_route(a)
    assert error.value.code == "taxproviders.provider_disabled"
    flag = FeatureFlag.objects.create(name="taxpayments.fake_flag", everyone=None)
    flag.organisations.add(a)
    assert isinstance(resolve_route(a).provider, FakeProvider)
    with pytest.raises(ProviderUnavailable):
        resolve_route(b)
    assert [e.key for e in registry.available_for(a)] == ["fake", "stub", "stub_http"]
    assert "fake" not in [e.key for e in registry.available_for(b)]


def test_validation_codes() -> None:
    a, other = org("A Co."), org("B Co.", chart=True)
    with pytest.raises(TaxProviderError) as error:
        route(a, "provider")
    assert codes(error.value) == {"taxproviders.route.provider_required"}
    with pytest.raises(TaxProviderError) as error:
        route(a, "provider", "nope")
    assert codes(error.value) == {"taxproviders.route.provider_unknown"}
    with pytest.raises(TaxProviderError) as error:
        route(a, "provider", "fake", source_account=chequing(other))
    assert codes(error.value) == {"taxproviders.route.source_account"}
    with pytest.raises(TaxProviderError) as error:
        route(a, "card")
    assert codes(error.value) == {"taxproviders.route.invalid"}


def test_one_live_config_per_organisation() -> None:
    a = org()
    route(a, "assisted_only")
    with org_context(a), pytest.raises(IntegrityError), transaction.atomic():
        TaxPaymentRouteConfig.objects.bulk_create(
            [TaxPaymentRouteConfig(organisation=a, route="assisted_only")]
        )


def test_registry_get_unknown_key() -> None:
    with pytest.raises(ProviderUnavailable):
        registry.get("missing")
    assert isinstance(registry.get("fake"), FakeProvider)
    with pytest.raises(ValueError):
        registry.register(FakeProvider, route="wire")

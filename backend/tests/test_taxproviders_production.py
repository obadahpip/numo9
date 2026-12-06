"""P-06-T12 — the production provider adapter skeleton (ADR-0017): behind the feature flag, no
request while unconfigured, and its sandbox contract run reported "not executed — no provider".
"""

from __future__ import annotations

import os

import pytest
from django.test import override_settings

from numo9.platform.models import FeatureFlag
from numo9.taxproviders.adapters.production import ProductionTaxPaymentProvider
from numo9.taxproviders.interface import ProviderUnavailable, resolve_route
from numo9.taxproviders.registry import PRODUCTION_FLAG, registry
from tests.taxprovider_helpers import obligation, org, request, route

SANDBOX = os.environ.get("NUMO9_TAXPAY_PROVIDER_SANDBOX_URL", "")
pytestmark = pytest.mark.django_db


def test_behind_the_feature_flag() -> None:
    a, b = org("A Co."), org("B Co.")
    route(a, "provider", "production")
    route(b, "provider", "production")
    entry = registry.entry("production")
    assert entry is not None and entry.flag == PRODUCTION_FLAG == "taxpayments.production_provider"
    with pytest.raises(ProviderUnavailable) as error:
        resolve_route(a)
    assert error.value.code == "taxproviders.provider_disabled"
    flag = FeatureFlag.objects.create(name=PRODUCTION_FLAG, everyone=None)
    flag.organisations.add(a)
    assert isinstance(resolve_route(a).provider, ProductionTaxPaymentProvider)
    with pytest.raises(ProviderUnavailable):
        resolve_route(b)


def test_unconfigured_never_sends_and_says_why() -> None:
    adapter = ProductionTaxPaymentProvider()
    with override_settings(NUMO9_TAXPAY_PROVIDER_URL=""):
        health = adapter.health()
        assert (health.ok, health.configured) == (False, False)
        assert "ADR-0017" in health.message
        for call in (
            lambda: adapter.quote(obligation()),
            lambda: adapter.initiate(request(), "k"),
            lambda: adapter.status("R"),
            lambda: adapter.cancel("R"),
        ):
            with pytest.raises(ProviderUnavailable) as error:
                call()
            assert error.value.code == "taxproviders.not_configured"


def test_configured_but_not_mapped() -> None:
    with override_settings(NUMO9_TAXPAY_PROVIDER_URL="https://provider.invalid"):
        adapter = ProductionTaxPaymentProvider()
        assert adapter.health().configured and not adapter.health().ok
        with pytest.raises(ProviderUnavailable) as error:
            adapter.quote(obligation())
    assert error.value.code == "taxproviders.not_configured"


@pytest.mark.skipif(not SANDBOX, reason="not executed — no provider (ADR-0017 pending)")
def test_production_sandbox_contract() -> None:  # pragma: no cover - needs a provider sandbox
    """Runs the P-06-T16 contract suite against the provider's sandbox once it exists."""
    with override_settings(NUMO9_TAXPAY_PROVIDER_URL=SANDBOX):
        assert ProductionTaxPaymentProvider().health().ok

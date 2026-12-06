"""Q-01-T16 — organisation trial funnel of the website: account → organisation + province + BN
(optional) → package (A-02 sign-up, U-05 trial). Duplicate BN / email get their own messages on
their own fields; the chosen package and interval are kept for the subscription."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.catalogue.models import Product
from numo9.entitlements.models import Subscription, SubscriptionStatus, TrialRegistry
from numo9.entitlements.trials import normalise_email, register_trial
from numo9.founding.models import AcquisitionAttribution
from numo9.orgsettings.models import OrganisationSettings, RegistrationType, TaxRegistration
from numo9.packages.models import Package, PackagePrice, PackageProduct, PackageStatus
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationStatus

pytestmark = pytest.mark.django_db

API = "/_allauth/browser/v1"
PASSWORD = "correct horse battery 42"  # noqa: S105 — test credential
BN = "123456782"  # valid check digit


def signup(body: dict[str, Any]) -> Any:
    return Client().post(f"{API}/auth/signup", json.dumps(body), content_type="application/json")


def errors(response: Any) -> dict[str, str]:
    return {e.get("param", ""): e["code"] for e in response.json().get("errors", [])}


@pytest.fixture
def growth() -> Package:
    package = Package.objects.create(code="growth", name_i18n={"en-CA": "Growth"})
    PackageProduct.objects.create(package=package, product=Product.objects.get(code="payroll"))
    package.status = PackageStatus.ACTIVE
    package.save()
    PackagePrice.objects.create(
        package=package, interval="year", amount_cents=59000, effective_from=dt.date(2026, 1, 1)
    )
    return package


def funnel(**overrides: str) -> dict[str, str]:
    body = {
        "path": "organisation",
        "name": "Sam Roy",
        "email": "sam@refined.ca",
        "password": PASSWORD,
        "organisation_name": "Refined Interiors Inc.",
        "province": "QC",
        "business_number": "123 456 782 RT0001",
        "package": "growth",
        "interval": "year",
        "locale": "fr-ca",
    }
    body.update(overrides)
    return body


def test_funnel_creates_the_trial_organisation_with_province_bn_and_chosen_package(
    growth: Package,
) -> None:
    response = signup(funnel())
    assert response.status_code == 401, response.json()  # verify email next
    user = User.objects.get(email="sam@refined.ca")
    organisation = OrganisationMember.objects.get(user=user).organisation
    assert organisation.status == OrganisationStatus.TRIAL
    settings = OrganisationSettings._base_manager.get(organisation=organisation)
    assert settings.mailing_province == "QC"
    registration = TaxRegistration._base_manager.get(organisation=organisation)
    assert (registration.type, registration.number) == (RegistrationType.BN, BN)
    subscription = Subscription._base_manager.get(organisation=organisation)
    assert subscription.status == SubscriptionStatus.TRIALING
    assert TrialRegistry.objects.get(organisation=organisation).normalised_bn == BN
    attribution = AcquisitionAttribution.objects.get(organisation=organisation)
    assert (attribution.chosen_package, attribution.chosen_interval) == ("growth", "year")


def test_bn_and_province_are_optional(growth: Package) -> None:
    body = funnel()
    for field in ("business_number", "province", "package", "interval"):
        body.pop(field)
    assert signup(body).status_code == 401
    organisation = Organisation.objects.get(name="Refined Interiors Inc.")
    assert not TaxRegistration._base_manager.filter(organisation=organisation).exists()
    assert TrialRegistry.objects.get(organisation=organisation).normalised_bn == ""


def test_invalid_bn_is_refused_on_its_field(growth: Package) -> None:
    response = signup(funnel(business_number="123456789"))  # wrong check digit
    assert response.status_code == 400
    assert errors(response) == {"business_number": "business_number_invalid"}
    assert not User.objects.exists()


def test_bn_that_already_had_a_trial_gets_the_duplicate_bn_message(growth: Package) -> None:
    earlier = Organisation.objects.create(name="Refined Interiors (old)")
    register_trial(earlier, bn=BN, email="someone@else.ca")
    response = signup(funnel())
    assert response.status_code == 400
    assert errors(response) == {"business_number": "trial_already_used"}
    message = response.json()["errors"][0]["message"]
    assert "Business Number" in message and "Choose a package" in message
    assert not User.objects.filter(email="sam@refined.ca").exists()


def test_email_that_already_had_a_trial_gets_the_duplicate_email_message(growth: Package) -> None:
    earlier = Organisation.objects.create(name="Earlier Co.")
    # plus-addressing is the same address once normalised
    register_trial(earlier, email=normalise_email("sam+old@refined.ca"))
    response = signup(funnel(business_number=""))
    assert response.status_code == 400
    assert errors(response) == {"email": "trial_already_used"}
    assert "email address" in response.json()["errors"][0]["message"]


def test_package_not_on_sale_is_refused(growth: Package) -> None:
    response = signup(funnel(package="retired"))
    assert response.status_code == 400
    assert errors(response) == {"package": "package_not_offered"}

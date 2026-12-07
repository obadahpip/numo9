"""Sign-up form (A-02-T02), used by django-allauth's headless sign-up endpoint.

Four fields for the person — path, name, email, password — plus the name of what they create:

- ``path = "accountant"`` → a free **practice** named ``practice_name`` in ``province``
  (optional; the website's accountant funnel asks for it, Q-01-T15); the user is its practice
  admin (flow F1: then a demo organisation, U-07);
- ``path = "organisation"`` → a trial **organisation** named ``organisation_name``; the user is
  its owner (flow F4: subscribe later, U-04/U-05). The website's trial funnel (Q-01-T16) also
  sends the ``province`` (kept in the organisation settings' address), an optional Business
  Number (``business_number``, kept as the organisation's BN registration — one free trial per BN
  and per email, U-05-T06: a used BN is refused on that field) and the package and billing
  interval chosen on the pricing page (``package``, ``interval``, kept with the acquisition
  attribution so the subscription can start from them).

The user, the practice or organisation and the membership are created in one transaction with
the account; the email address must still be verified before the first login.
"""

from __future__ import annotations

from typing import Any

from django import forms
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from numo9.orgsettings.validators import Province
from numo9.packages.models import BillingInterval, Package
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationRole,
    OrganisationStatus,
    Practice,
    PracticeMember,
    PracticeRole,
)

from .models import Locale, User, default_time_format


class SignupPath:
    ACCOUNTANT = "accountant"
    ORGANISATION = "organisation"
    CHOICES = (
        (ACCOUNTANT, _("I'm an accountant")),
        (ORGANISATION, _("I run a business")),
    )


class SignupForm(forms.Form):
    path = forms.ChoiceField(label=_("Who are you?"), choices=SignupPath.CHOICES)
    name = forms.CharField(label=_("Your name"), max_length=150, strip=True)
    practice_name = forms.CharField(
        label=_("Practice name"), max_length=200, strip=True, required=False
    )
    organisation_name = forms.CharField(
        label=_("Business name"), max_length=200, strip=True, required=False
    )
    locale = forms.ChoiceField(label=_("Language"), choices=Locale.choices, required=False)
    # Website sign-up funnels (Q-01-T15/T16): where the practice or the business is.
    province = forms.ChoiceField(
        label=_("Province or territory"), choices=Province.choices, required=False
    )
    business_number = forms.CharField(
        label=_("Business Number"), max_length=32, strip=True, required=False
    )
    package = forms.CharField(label=_("Package"), max_length=32, strip=True, required=False)
    interval = forms.ChoiceField(
        label=_("Billing interval"), choices=BillingInterval.choices, required=False
    )
    # Acquisition attribution (U-08-T07): optional, sent by the sign-up page from its link.
    referral_source = forms.CharField(max_length=100, required=False)
    utm_source = forms.CharField(max_length=100, required=False)
    utm_medium = forms.CharField(max_length=100, required=False)
    utm_campaign = forms.CharField(max_length=100, required=False)
    utm_term = forms.CharField(max_length=100, required=False)
    utm_content = forms.CharField(max_length=100, required=False)
    promo_code = forms.CharField(max_length=64, required=False)
    referrer = forms.CharField(max_length=500, required=False)
    landing_path = forms.CharField(max_length=300, required=False)  # first touch (Q-02-T06)
    referral_code = forms.CharField(max_length=100, required=False)  # the lead forms' name

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        path = data.get("path")
        if path == SignupPath.ACCOUNTANT and not data.get("practice_name"):
            self.add_error(
                "practice_name",
                forms.ValidationError(
                    _("Enter your practice's name, e.g. 'Maple Leaf Accounting'."),
                    code="practice_name_required",
                ),
            )
        if path == SignupPath.ORGANISATION:
            self._clean_business_number(data)
            self._clean_package(data)
            self._check_trial(data)
        if path == SignupPath.ORGANISATION and not data.get("organisation_name"):
            self.add_error(
                "organisation_name",
                forms.ValidationError(
                    _("Enter your business name, e.g. 'Refined Interiors Inc.'."),
                    code="organisation_name_required",
                ),
            )
        return data

    def _clean_business_number(self, data: dict[str, Any]) -> None:
        """Optional BN (Q-01-T16): nine digits with a valid check digit, spaces or an RT0001-style
        program suffix allowed; kept as the nine-digit BN."""
        from numo9.entitlements.trials import normalise_bn

        raw = data.get("business_number") or ""
        if not raw:
            return
        bn = normalise_bn(raw)
        if not bn:
            self.add_error(
                "business_number",
                forms.ValidationError(
                    _(
                        "Enter the 9-digit Business Number from your CRA letters, e.g. "
                        "123456782 — or leave it empty and add it later."
                    ),
                    code="business_number_invalid",
                ),
            )
            return
        data["business_number"] = bn

    def _clean_package(self, data: dict[str, Any]) -> None:
        """The package chosen on the pricing page (Q-01-T16) must be one on sale."""
        code = data.get("package") or ""
        if code and not Package.objects.offered().filter(code=code).exists():
            self.add_error(
                "package",
                forms.ValidationError(
                    _("That package isn't on sale any more. Choose one of today's packages."),
                    code="package_not_offered",
                ),
            )

    def _check_trial(self, data: dict[str, Any]) -> None:
        """One free trial per owner email and per BN (U-05-T06): refuse the organisation path up
        front, on the field that matched (a used BN on ``business_number``)."""
        from numo9.entitlements.trials import (
            TRIAL_ALREADY_USED_CODE,
            TrialAlreadyUsed,
            check_trial_available,
            normalise_email,
        )

        email = normalise_email(str(data.get("email") or self.data.get("email") or ""))
        bn = (data.get("business_number") or "") if "business_number" not in self.errors else ""
        try:
            check_trial_available(email=email, bn=bn)
        except TrialAlreadyUsed as refused:
            field = "business_number" if refused.field == "bn" else "email"
            self.add_error(
                field, forms.ValidationError(refused.messages[0], code=TRIAL_ALREADY_USED_CODE)
            )

    def signup(self, request: HttpRequest, user: User) -> None:
        """Called by allauth inside the sign-up transaction, after the user is saved."""
        from numo9.founding.attribution import record_attribution
        from numo9.founding.models import AcquisitionSource

        data = self.cleaned_data
        user.name = data["name"]
        user.locale = data.get("locale") or Locale.EN_CA
        user.time_format = default_time_format(user.locale)
        user.save(update_fields=["name", "locale", "time_format"])
        if data["path"] == SignupPath.ACCOUNTANT:
            practice = Practice.objects.create(
                name=data["practice_name"], province=data.get("province") or ""
            )
            PracticeMember.objects.create(
                practice=practice, user=user, role=PracticeRole.PRACTICE_ADMIN
            )
            record_attribution(
                practice=practice, source=AcquisitionSource.ACCOUNTANT_SIGNUP, data=data
            )
        else:
            # The funnel's language (X-03-T10: locale=fr-ca from the French site) is also the
            # new organisation's interface and document default (X-01-T03).
            organisation = Organisation.objects.create(
                name=data["organisation_name"],
                status=OrganisationStatus.TRIAL,
                locale=user.locale,
                default_ui_locale=user.locale,
                default_document_locale=user.locale,
            )
            OrganisationMember.objects.create(
                organisation=organisation, user=user, role=OrganisationRole.OWNER
            )
            record_attribution(
                organisation=organisation, source=AcquisitionSource.SELF_SIGNUP, data=data
            )
            _record_where_and_who(organisation, data)
            from numo9.entitlements.trials import start_trial

            # every new organisation starts its free trial (U-05-T05), one per email (T06)
            start_trial(organisation, email=user.email)


def _record_where_and_who(organisation: Organisation, data: dict[str, Any]) -> None:
    """Website trial funnel (Q-01-T16): the province goes into the organisation settings'
    address, the BN becomes the organisation's BN registration (before the trial starts, so the
    trial registry records it, U-05-T06)."""
    from numo9.orgsettings.models import RegistrationType, TaxRegistration
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    province = data.get("province") or ""
    bn = data.get("business_number") or ""
    if not province and not bn:
        return
    with org_context(organisation):
        if province:
            settings = get_settings(organisation)
            settings.mailing_province = province
            settings.save()
        if bn:
            TaxRegistration.objects.create(
                organisation=organisation, type=RegistrationType.BN, number=bn
            )

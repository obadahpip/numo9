"""Q-02-T02 — ``Lead`` model (platform-level, not organisation-owned).

Acceptance (migration clean): the migration applies on the reused test database, ``Lead`` is a
platform model (allow-list, no organisation, no RLS) and the database holds the CASL rules — a
ticked consent box has its time and wording version, a newsletter lead has express consent, an
email address is kept until the lead is anonymised; type and status are from their lists.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from numo9.leads.consent import CONSENT_TEXTS, CURRENT_VERSION, current
from numo9.leads.models import Lead, LeadStatus, LeadType
from numo9.tenancy.checks import PLATFORM_MODELS
from numo9.tenancy.models import OrgOwnedModel

pytestmark = pytest.mark.django_db


def _lead(**overrides: Any) -> Lead:
    values: dict[str, Any] = {
        "type": LeadType.CONTACT,
        "name": "Dana Lee",
        "email": "dana@mapleleafcpa.ca",
        "province": "ON",
        "message": "We'd like to move 40 clients.",
    }
    values.update(overrides)
    return Lead.objects.create(**values)


def _refused(**overrides: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        _lead(**overrides)


def test_lead_is_a_platform_model_without_organisation() -> None:
    assert "leads.Lead" in PLATFORM_MODELS
    assert not issubclass(Lead, OrgOwnedModel)
    assert "organisation" not in {f.name for f in Lead._meta.get_fields()}
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = 'leads_lead'")
        assert cursor.fetchone() == (False,)


def test_defaults_and_source_label() -> None:
    lead = _lead()
    assert lead.status == LeadStatus.NEW
    assert lead.locale == "en-ca"
    assert lead.assigned_to is None and lead.notified_at is None
    assert lead.source == "direct"
    lead.referral_code = "CPA-BC"
    assert lead.source == "ref: CPA-BC"
    lead.utm_source, lead.utm_medium = "google", "cpc"
    assert lead.source == "google / cpc"
    assert str(lead).startswith("Contact · ")


def test_newest_first() -> None:
    first = _lead(email="a@example.ca")
    second = _lead(email="b@example.ca")
    assert list(Lead.objects.all()) == [second, first]


def test_type_and_status_must_be_known() -> None:
    _refused(type="phone")
    _refused(status="archived")


def test_ticked_consent_needs_time_and_wording_version() -> None:
    _refused(consent_marketing=True)
    _refused(consent_marketing=True, consent_at=timezone.now())
    _refused(consent_marketing=True, consent_text_version=CURRENT_VERSION)
    lead = _lead(
        consent_marketing=True, consent_at=timezone.now(), consent_text_version=CURRENT_VERSION
    )
    assert lead.consent_marketing


def test_newsletter_needs_express_consent() -> None:
    _refused(type=LeadType.NEWSLETTER, name="")
    lead = _lead(
        type=LeadType.NEWSLETTER,
        name="",
        consent_newsletter=True,
        consent_at=timezone.now(),
        consent_text_version=CURRENT_VERSION,
    )
    assert lead.type == "newsletter"


def test_email_kept_until_anonymised() -> None:
    _refused(email="")
    lead = _lead(email="", name="", anonymised_at=timezone.now())
    assert lead.anonymised_at is not None


def test_consent_wording_versions() -> None:
    assert current().version == CURRENT_VERSION
    assert CURRENT_VERSION in CONSENT_TEXTS
    assert "unsubscribe" in str(current().newsletter)

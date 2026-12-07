"""X-03-T11 — the portal language per portal user (``User.locale``, the portal user's own
setting): the switcher's ``PUT o/<org>/portal/language`` saves it and sets the web app's
``numo9_locale`` cookie in the same answer; the **next email** to that person follows it — a
portal message notification, and the owner's dunning reminder with the amount in their format.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.billing.dunning import run_dunning
from numo9.entitlements.models import Subscription
from numo9.notifications.models import EmailMessage
from numo9.tenancy.context import org_context
from tests.billing_helpers import (
    FakeGateway,
    deliver,
    owned_org,
    sold_package,
    stripe_event,
    stripe_invoice,
)
from tests.portal_helpers import browser
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


def switch(client: Any, org: Any, locale: str) -> Any:
    return client.put(
        f"/api/v1/o/{org.public_id}/portal/language",
        {"locale": locale},
        content_type="application/json",
    )


def test_switch_to_french_then_next_portal_email_is_french(
    s3: str, django_capture_on_commit_callbacks: Any
) -> None:
    w = EngagementWorld()
    ana = browser(w.ana)
    answer = switch(ana, w.maple, "fr-ca")
    assert answer.status_code == 200 and answer.json() == {"locale": "fr-ca"}
    assert answer.cookies["numo9_locale"].value == "fr-CA"  # the web app follows at once
    w.ana.refresh_from_db()
    assert w.ana.locale == "fr-ca"
    session = ana.get(f"/api/v1/o/{w.maple.public_id}/portal/session").json()
    assert session["person"]["locale"] == "fr-ca"

    with django_capture_on_commit_callbacks(execute=True):
        thread = ana.post(
            f"/api/v1/o/{w.maple.public_id}/portal/threads",
            {"subject": "Questions de fin d’année", "body": "Avez-vous besoin des relevés?"},
            content_type="application/json",
        ).json()
    sam = browser(w.sam)
    with django_capture_on_commit_callbacks(execute=True):
        reply = sam.post(
            f"/api/v1/practice/portal-threads/{thread['id']}",
            {"practice": str(w.firm.public_id), "body": "Yes please — December too."},
            content_type="application/json",
        )
    assert reply.status_code == 201
    with org_context(w.maple):
        to_ana = EmailMessage.objects.filter(to_email=w.ana.email).order_by("-pk").first()
        to_sam = EmailMessage.objects.filter(to_email=w.sam.email).order_by("-pk").first()
    assert to_ana is not None and to_ana.language == "fr-ca"
    assert to_ana.subject.startswith("Sam Patel\N{NO-BREAK SPACE}: ")  # French typography
    assert to_sam is not None and to_sam.language == "en-ca"  # each person their own language

    # back to English: the next email is English again
    assert switch(ana, w.maple, "en-ca").json() == {"locale": "en-ca"}
    with django_capture_on_commit_callbacks(execute=True):
        sam.post(
            f"/api/v1/practice/portal-threads/{thread['id']}",
            {"practice": str(w.firm.public_id), "body": "One more thing."},
            content_type="application/json",
        )
    with org_context(w.maple):
        latest = EmailMessage.objects.filter(to_email=w.ana.email).order_by("-pk").first()
    assert latest is not None and latest.language == "en-ca"
    assert latest.subject.startswith("Sam Patel: ")


def test_french_owner_gets_the_dunning_reminder_in_french_with_french_amount() -> None:
    FakeGateway.reset()
    sold_package("growth")
    org, owner = owned_org()
    owner.locale = "fr-ca"
    owner.save(update_fields=["locale"])
    Subscription._base_manager.filter(organisation=org).update(
        stripe_customer_id="cus_test_0001", stripe_subscription_id="sub_1", status="active"
    )
    failed = 1_790_000_000
    deliver(stripe_event("invoice.payment_failed", stripe_invoice(status="open"), created=failed))
    run_dunning(dt.datetime.fromtimestamp(failed, tz=dt.UTC) + dt.timedelta(hours=1))
    email = EmailMessage.platform_messages.filter(kind__startswith="dunning").get()
    assert email.language == "fr-ca"
    assert "55,37\xa0$" in email.text_body and "$55.37" not in email.text_body  # fr-CA format

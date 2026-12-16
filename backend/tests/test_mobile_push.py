"""Y-01-T26 — the push channel of the notification service (Expo Push API, mocked HTTP).

Checked: an event that goes in the app also goes to the person's signed-in phone, after commit,
through Expo's send endpoint (``requests``, no SDK) — amount-free on the lock screen by default,
with amounts when the person chose so; the per-category push preference turns it off; people
without a phone keep exactly their in-app/email channels; Expo's ``DeviceNotRegistered`` (in the
ticket or in the receipt, checked by the receipts job) marks the push token revoked while the
device stays signed in; an unreachable Expo is retried; the console's "send test push" reaches
one device and is audited, and needs ``platform.flags.manage``; ``GET/PATCH /mobile/preferences``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.mobile.models import DELIVERED, FAILED, SENT, UNDELIVERED, MobileDevice, PushMessage
from numo9.notifications import push
from numo9.notifications.services import notify, set_preference
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.mobile_helpers import IPHONE, signed_in_app
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db

TOKEN = IPHONE["push_token"]


class Expo:
    """A fake Expo Push API: records the bodies, answers with the queued tickets/receipts."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.tickets: list[dict[str, Any]] | None = None
        self.receipts: dict[str, Any] = {}
        self.fail = False

    def post(self, url: str, json: Any = None, headers: Any = None, timeout: Any = None) -> Any:
        self.calls.append((url, json))
        response = mock.Mock()
        if self.fail:
            response.status_code, response.text = 503, "unavailable"
            return response
        response.status_code = 200
        if url.endswith("/getReceipts"):
            response.json.return_value = {"data": self.receipts}
        else:
            tickets = self.tickets or [
                {"status": "ok", "id": f"ticket-{i}"} for i, _ in enumerate(json)
            ]
            response.json.return_value = {"data": tickets}
        return response

    def sent(self) -> list[dict[str, Any]]:
        return [m for url, body in self.calls if url.endswith("/send") for m in body]


@pytest.fixture
def expo() -> Iterator[Expo]:
    fake = Expo()
    with mock.patch("numo9.notifications.push.requests.post", fake.post):
        yield fake


@pytest.fixture
def worker() -> Iterator[None]:
    """Queued pushes are sent at once by an in-process worker when the transaction commits."""

    def run(args: Any = None, kwargs: Any = None, **options: Any) -> None:
        push.send_push.apply(args=args, kwargs=kwargs)

    with mock.patch.object(push.send_push, "apply_async", run):
        yield


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def _member(org: Organisation, email: str = "dana@maple.ca") -> Any:
    user = make_user(email)
    OrganisationMember.objects.create(organisation=org, user=user, role="owner")
    return user


def _receipt(org: Organisation, user: Any) -> Any:
    return notify(
        "billing.receipt",
        [user],
        params={"amount": "$1,234.50", "organisation": org.name, "number": "N9-0042"},
        link="/settings/subscription",
        organisation=org,
    )


def test_event_reaches_the_phone_without_amounts(
    org: Organisation, expo: Expo, worker: None, django_capture_on_commit_callbacks: Any
) -> None:
    dana = _member(org)
    signed_in_app()
    with django_capture_on_commit_callbacks(execute=True):
        sent = _receipt(org, dana)
    assert sent.to(dana) == ["in_app", "email", "push"]
    [message] = expo.sent()
    assert message["to"] == TOKEN
    assert message["title"] == "Receipt: ••• paid for Maple & Pine Supply Co."
    assert "1,234" not in message["title"] + message["body"]
    assert message["data"]["link"] == "/settings/subscription"
    assert message["data"]["event"] == "billing.receipt"
    assert message["data"]["organisation"] == str(org.public_id)
    row = PushMessage.objects.get()
    assert row.status == SENT and row.ticket_id == "ticket-0"
    assert row.payload == {}  # the text is not kept once sent


def test_amounts_shown_when_the_person_chose_so(
    org: Organisation, expo: Expo, worker: None, django_capture_on_commit_callbacks: Any
) -> None:
    dana = _member(org)
    app, _ = signed_in_app()
    assert app.get("/api/v1/mobile/preferences").json() == {"show_amounts": False}
    changed = app.patch("/api/v1/mobile/preferences", {"show_amounts": True})
    assert changed.status_code == 200 and changed.json() == {"show_amounts": True}
    with django_capture_on_commit_callbacks(execute=True):
        _receipt(org, dana)
    assert expo.sent()[0]["title"] == "Receipt: $1,234.50 paid for Maple & Pine Supply Co."


def test_push_preference_per_category_and_no_phone_no_push(
    org: Organisation, expo: Expo, worker: None, django_capture_on_commit_callbacks: Any
) -> None:
    dana = _member(org)
    lee = _member(org, "lee@maple.ca")
    signed_in_app()
    with org_context(org):
        preference = set_preference(dana, "billing", push=False)
    assert preference.push is False and preference.email is True
    with django_capture_on_commit_callbacks(execute=True):
        sent = notify(
            "billing.receipt",
            [dana, lee],
            params={"amount": "$5.00", "organisation": org.name, "number": "1"},
            organisation=org,
        )
    assert sent.to(dana) == ["in_app", "email"]
    assert sent.to(lee) == ["in_app", "email"]  # no phone: exactly as before
    assert expo.sent() == [] and not PushMessage.objects.exists()


def test_preferences_api_exposes_push(org: Organisation) -> None:
    from django.test import Client

    dana = _member(org)
    browser = Client()
    browser.force_login(dana)
    url = f"/api/v1/o/{org.public_id}/notifications/preferences"
    rows = {row["category"]: row for row in browser.get(url).json()["results"]}
    assert rows["billing"]["push"] is True and rows["jobs"]["push"] is False
    changed = browser.patch(
        url, {"category": "jobs", "push": True}, content_type="application/json"
    )
    assert changed.status_code == 200 and changed.json()["push"] is True


def test_device_not_registered_in_the_ticket_revokes_the_token(
    org: Organisation, expo: Expo, worker: None, django_capture_on_commit_callbacks: Any
) -> None:
    dana = _member(org)
    signed_in_app()
    expo.tickets = [
        {
            "status": "error",
            "message": '"ExponentPushToken[x]" is not a registered push notification recipient',
            "details": {"error": "DeviceNotRegistered"},
        }
    ]
    with django_capture_on_commit_callbacks(execute=True):
        _receipt(org, dana)
    row = PushMessage.objects.get()
    assert row.status == FAILED and row.error == "DeviceNotRegistered"
    device = MobileDevice.objects.get()
    assert device.push_token_revoked_at is not None and device.revoked_at is None
    with django_capture_on_commit_callbacks(execute=True):
        assert "push" not in _receipt(org, dana).to(dana)


def test_receipts_job_marks_invalid_tokens_revoked(expo: Expo) -> None:
    make_user()
    make_user("lee@maple.ca")
    signed_in_app()
    other_phone = "ExponentPushToken[yyyyyyyyyyyyyyyyyyyy]"
    signed_in_app(
        "lee@maple.ca", device_id="ANDROID-INSTALL-0002", platform="android", push_token=other_phone
    )
    dana_device, lee_device = MobileDevice.objects.order_by("user__email")
    long_ago = timezone.now() - dt.timedelta(minutes=20)
    gone = PushMessage.objects.create(
        device=dana_device, kind="x", status=SENT, ticket_id="t-gone", sent_at=long_ago
    )
    fine = PushMessage.objects.create(
        device=lee_device, kind="x", status=SENT, ticket_id="t-fine", sent_at=long_ago
    )
    fresh = PushMessage.objects.create(
        device=lee_device, kind="x", status=SENT, ticket_id="t-new", sent_at=timezone.now()
    )
    expo.receipts = {
        "t-gone": {"status": "error", "details": {"error": "DeviceNotRegistered"}},
        "t-fine": {"status": "ok"},
    }
    result = push.check_push_receipts.run()
    assert result == {"delivered": 1, "undelivered": 1, "revoked": 1, "expired": 0}
    assert expo.calls[-1][1] == {"ids": ["t-gone", "t-fine"]}  # not the fresh ticket yet
    gone.refresh_from_db()
    fine.refresh_from_db()
    fresh.refresh_from_db()
    assert (gone.status, fine.status, fresh.status) == (UNDELIVERED, DELIVERED, SENT)
    dana_device.refresh_from_db()
    lee_device.refresh_from_db()
    assert dana_device.push_token_revoked_at is not None
    assert lee_device.push_token_revoked_at is None


def test_unreachable_expo_is_retried(expo: Expo) -> None:
    make_user()
    signed_in_app()
    row = PushMessage.objects.create(
        device=MobileDevice.objects.get(), kind="test", payload={"title": "t", "body": "b"}
    )
    expo.fail = True
    push.send_push.apply(args=[[row.pk]])  # in-process: the retries run at once
    assert len(expo.calls) == 1 + push.send_push.max_retries
    row.refresh_from_db()
    assert row.status == "queued"  # nothing lost


def test_console_test_push(
    expo: Expo, worker: None, django_capture_on_commit_callbacks: Any
) -> None:
    make_user()
    _, device = signed_in_app()
    admin = staff("platform_owner")
    found = admin.get("/api/v1/platform/mobile/devices", {"email": "DANA@maple.ca"})
    assert [row["id"] for row in found.json()["results"]] == [device["id"]]
    with django_capture_on_commit_callbacks(execute=True):
        response = admin.post(
            "/api/v1/platform/mobile/test-push",
            {"device": device["id"]},
            content_type="application/json",
        )
    assert response.status_code == 202, response.content
    [message] = expo.sent()
    assert message["to"] == TOKEN and message["title"] == "Test notification from Numo9"
    assert AuditEvent.platform_events.filter(action="mobile.push.test_sent").count() == 1

    MobileDevice.objects.update(push_token_revoked_at=timezone.now())
    refused = admin.post(
        "/api/v1/platform/mobile/test-push",
        {"device": device["id"]},
        content_type="application/json",
    )
    assert refused.status_code == 409 and refused.json()["code"] == "mobile.push_unavailable"
    support = staff("platform_support")
    denied = support.post(
        "/api/v1/platform/mobile/test-push",
        {"device": device["id"]},
        content_type="application/json",
    )
    assert denied.status_code in (403, 404)


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("Receipt: $1,234.50 paid", "Receipt: ••• paid"),
        ("Reçu : 1 234,50 $ payé", "Reçu : ••• payé"),
        ("Owing CAD 99.00 now", "Owing ••• now"),
        ("Invoice N9-0042 is due", "Invoice N9-0042 is due"),
    ],
)
def test_mask_amounts(text: str, masked: str) -> None:
    assert push.mask_amounts(text) == masked

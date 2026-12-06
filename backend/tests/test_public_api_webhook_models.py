"""W-01-T22 — webhook endpoints and the delivery log: HTTPS only (a plain http:// address is
refused by the model and by the database), private / loopback addresses refused (SSRF), known
events only, the signing secret encrypted at rest, deliveries keep the event id."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import override_settings
from django.utils import timezone

from numo9.public_api.models import (
    DeliveryStatus,
    EndpointStatus,
    WebhookDelivery,
    WebhookEndpoint,
)
from numo9.public_api.webhooks import SECRET_PREFIX, check_url, create_endpoint
from numo9.tenancy.context import org_context
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Any:
    return org_and_owner()[0]


def codes(error: ValidationError, field: str) -> list[str]:
    return [e.code for e in error.error_dict[field]]  # type: ignore[misc]


@pytest.mark.parametrize(
    "url",
    ["http://hooks.example.com/numo9", "ftp://hooks.example.com", "hooks.example.com/x"],
)
def test_non_https_url_refused(org: Any, url: str) -> None:
    with pytest.raises(ValidationError) as caught:
        create_endpoint(org, url=url, events=["invoice.posted"])
    assert "public_api.webhook.not_https" in codes(caught.value, "url")


def test_database_refuses_http_even_without_the_model_rules(org: Any) -> None:
    endpoint = create_endpoint(org, url="https://hooks.example.com/a", events=["invoice.posted"])
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        WebhookEndpoint._base_manager.filter(pk=endpoint.pk).update(url="http://hooks.example.com")


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost/hook",
        "https://127.0.0.1/hook",
        "https://10.0.0.7/hook",
        "https://192.168.1.20:8443/hook",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/hook",
        "https://[::ffff:10.0.0.1]/hook",
        "https://intranet/hook",
        "https://billing.internal/hook",
        "https://printer.local/hook",
    ],
)
def test_private_addresses_refused(url: str) -> None:
    problem = check_url(url)
    assert problem is not None and problem.code == "public_api.webhook.private"


def test_private_allowed_only_by_the_development_setting() -> None:
    with override_settings(NUMO9_WEBHOOKS_ALLOW_PRIVATE=True):
        assert check_url("https://localhost:8443/hook") is None
        assert check_url("http://localhost:8443/hook") is not None  # still HTTPS only


def test_credentials_in_url_refused() -> None:
    problem = check_url("https://user:pw@hooks.example.com/x")
    assert problem is not None and problem.code == "public_api.webhook.credentials"


def test_events_must_be_known_and_present(org: Any) -> None:
    with pytest.raises(ValidationError) as caught:
        create_endpoint(org, url="https://hooks.example.com/a", events=["invoice.deleted"])
    assert codes(caught.value, "events") == ["public_api.webhook.unknown_event"]
    with pytest.raises(ValidationError) as caught:
        create_endpoint(org, url="https://hooks.example.com/a", events=[])
    assert codes(caught.value, "events") == ["public_api.webhook.no_event"]
    with pytest.raises(ValidationError):  # the test event is sent on request, never subscribed
        create_endpoint(org, url="https://hooks.example.com/a", events=["webhook.test"])


def test_secret_encrypted_at_rest_and_endpoint_defaults(org: Any) -> None:
    endpoint = create_endpoint(
        org,
        url="https://hooks.example.com/numo9",
        events=["invoice.revised", "invoice.posted", "invoice.posted"],
        description="  ERP   sync ",
    )
    assert endpoint.secret.startswith(SECRET_PREFIX) and len(endpoint.secret) > 40
    assert endpoint.events == ["invoice.posted", "invoice.revised"]
    assert endpoint.description == "ERP sync"
    assert endpoint.status == EndpointStatus.ACTIVE and endpoint.failure_count == 0
    with org_context(org), connection.cursor() as cursor:
        cursor.execute("SELECT secret FROM public_api_webhookendpoint WHERE id = %s", [endpoint.pk])
        (raw,) = cursor.fetchone()
    assert endpoint.secret not in raw and raw.startswith("n9e1:")
    with org_context(org):
        assert WebhookEndpoint.objects.get(pk=endpoint.pk).secret == endpoint.secret
    assert endpoint.signing_secrets() == [endpoint.secret]


def test_delivery_rows_and_tenant_isolation(org: Any) -> None:
    other, _owner = org_and_owner("Harbour Café", "sam@harbour.ca")
    endpoint = create_endpoint(org, url="https://hooks.example.com/a", events=["invoice.posted"])
    event_id = uuid.uuid4()
    with org_context(org):
        delivery = WebhookDelivery.objects.create(
            organisation=org,
            endpoint=endpoint,
            event_id=event_id,
            event_type="invoice.posted",
            scheduled_at=timezone.now(),
        )
        assert delivery.status == DeliveryStatus.PENDING and delivery.attempt == 1
        with pytest.raises(IntegrityError), transaction.atomic():
            WebhookDelivery._base_manager.filter(pk=delivery.pk).update(attempt=0)
    with org_context(other):
        assert not WebhookEndpoint.objects.filter(pk=endpoint.pk).exists()
        assert not WebhookDelivery.objects.filter(pk=delivery.pk).exists()

"""E-05-T20 — optional paid provider adapter behind a feature flag (client decision).

Acceptance: swapping the provider changes no screen — the same receipt read by the on-server path
and by the paid reader gives capture items of the same shape (same keys, same field names, each
field with value, confidence, band and region; the values themselves equal) — only ``provider`` and
the confidence scores differ. Also: the flag is off by
default; on, the paid reader is used only when configured and its region is allowed (else the
on-server engine, with a note); the Azure answer is mapped (fields, words, boxes); errors map to
retry / no retry; no network in tests (a fake HTTP session).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from numo9.capture import pipeline, providers
from numo9.capture.api import item_detail
from numo9.capture.providers.azure import AzureProvider, parse
from numo9.capture.providers.base import ExtractionError, ProviderTimeout, ProviderUnavailable
from numo9.capture.providers.fixture import FixtureProvider
from numo9.platform.models import FeatureFlag
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document, result_of
from tests.files_helpers import api, owner_of

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

RECEIPT = (
    "Staples Canada ULC",
    "1 Yonge St, Toronto ON",
    "GST/HST No: 123456782 RT0001",
    "Invoice # 4821",
    "Date 2026-11-14",
    "Subtotal $50.00",
    "HST 13% $6.50",
    "TOTAL $56.50",
)


def word(content: str, x: float, y: float, confidence: float = 0.99) -> dict[str, Any]:
    width = 0.12 * len(content) / 2
    return {
        "content": content,
        "polygon": [x, y, x + width, y, x + width, y + 0.2, x, y + 0.2],
        "confidence": confidence,
    }


def azure_answer() -> dict[str, Any]:
    words = []
    for row, text in enumerate(RECEIPT):
        x = 0.5
        for token in text.split():
            words.append(word(token, x, 0.5 + row * 0.35))
            x += 0.12 * len(token) / 2 + 0.1

    def region(row: int) -> list[dict[str, Any]]:
        return [
            {
                "pageNumber": 1,
                "polygon": [
                    0.5,
                    0.5 + row * 0.35,
                    4,
                    0.5 + row * 0.35,
                    4,
                    0.7 + row * 0.35,
                    0.5,
                    0.7 + row * 0.35,
                ],
            }
        ]

    return {
        "status": "succeeded",
        "analyzeResult": {
            "pages": [
                {"pageNumber": 1, "width": 8.5, "height": 11, "unit": "inch", "words": words}
            ],
            "documents": [
                {
                    "fields": {
                        "VendorName": {
                            "valueString": "Staples Canada ULC",
                            "content": "Staples Canada ULC",
                            "confidence": 0.97,
                            "boundingRegions": region(0),
                        },
                        "VendorTaxId": {
                            "valueString": "123456782 RT0001",
                            "confidence": 0.93,
                            "boundingRegions": region(2),
                        },
                        "InvoiceId": {
                            "valueString": "4821",
                            "confidence": 0.96,
                            "boundingRegions": region(3),
                        },
                        "InvoiceDate": {
                            "valueDate": "2026-11-14",
                            "confidence": 0.95,
                            "boundingRegions": region(4),
                        },
                        "SubTotal": {
                            "valueCurrency": {"amount": 50.0, "currencyCode": "CAD"},
                            "confidence": 0.94,
                            "boundingRegions": region(5),
                        },
                        "TotalTax": {
                            "valueCurrency": {"amount": 6.5},
                            "confidence": 0.9,
                            "boundingRegions": region(6),
                        },
                        "InvoiceTotal": {
                            "valueCurrency": {"amount": 56.5},
                            "confidence": 0.98,
                            "boundingRegions": region(7),
                        },
                    }
                }
            ],
        },
    }


class Response:
    def __init__(self, status: int, body: Any = None, headers: dict[str, str] | None = None):
        self.status_code = status
        self._body = body or {}
        self.headers = headers or {}

    def json(self) -> Any:
        return self._body


class FakeSession:
    """Answers like the Document Intelligence REST API; records what was sent."""

    def __init__(self, polls: list[Response] | None = None, start: Response | None = None):
        self.sent: list[tuple[str, str, Any]] = []
        self.start = start or Response(
            202, headers={"Operation-Location": "https://di.example/ops/1"}
        )
        self.polls = polls or [Response(200, {"status": "running"}), Response(200, azure_answer())]

    def post(
        self, url: str, json: Any = None, headers: Any = None, timeout: Any = None
    ) -> Response:
        self.sent.append(("POST", url, json))
        return self.start

    def get(self, url: str, headers: Any = None, timeout: Any = None) -> Response:
        self.sent.append(("GET", url, None))
        return self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]


@pytest.fixture
def paid(settings: Any) -> Iterator[FakeSession]:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    settings.NUMO9_CAPTURE_AZURE_ENDPOINT = "https://numo9-eu.cognitiveservices.azure.com"
    settings.NUMO9_CAPTURE_AZURE_KEY = "test-key"  # noqa: S105 (fake)
    settings.NUMO9_CAPTURE_AZURE_REGION = "eu"
    settings.NUMO9_CAPTURE_ALLOWED_REGIONS = ("eu",)
    session = FakeSession()
    providers.register(AzureProvider(session, poll_interval=0))
    yield session
    providers.register(AzureProvider())


def flag_on(org: Organisation) -> None:
    flag, _ = FeatureFlag.objects.get_or_create(
        name=providers.PAID_FLAG, defaults={"everyone": False}
    )
    flag.everyone = None
    flag.save()
    flag.organisations.add(org)


def test_the_flag_is_off_by_default(paid: FakeSession) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    FeatureFlag.objects.get_or_create(name=providers.PAID_FLAG, defaults={"everyone": False})
    provider, notes = providers.for_organisation(org)
    assert (provider.key, notes) == ("fixture", [])


def test_on_configured_and_allowed_the_paid_reader_is_used(
    paid: FakeSession, settings: Any
) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    other = Organisation.objects.create(name="Other Co.")
    flag_on(org)
    assert providers.for_organisation(org)[0].key == "azure_di"
    assert providers.for_organisation(other)[0].key == "fixture"  # per organisation
    settings.NUMO9_CAPTURE_AZURE_REGION = "us"
    provider, notes = providers.for_organisation(org)
    assert (provider.key, notes) == ("onserver", ["provider_region_refused"])
    settings.NUMO9_CAPTURE_AZURE_KEY = ""
    provider, notes = providers.for_organisation(org)
    assert (provider.key, notes) == ("onserver", ["provider_unconfigured"])


def test_the_answer_is_mapped() -> None:
    result = parse(azure_answer())
    assert result.provider == "azure_di" and result.pages[0].width == 8.5
    assert {n: c.value for n, c in result.fields.items()} == {
        "supplier_name": "Staples Canada ULC",
        "supplier_bn": "123456782",
        "invoice_number": "4821",
        "date": "2026-11-14",
        "subtotal": "50.00",
        "tax_total": "6.50",
        "total": "56.50",
    }
    total = result.fields["total"]
    assert total.confidence == 0.98 and total.box is not None
    assert 0 < total.box.y0 < total.box.y1 < 1
    assert any(line.text == "TOTAL $56.50" for line in result.lines())


def test_only_the_bytes_are_sent(paid: FakeSession) -> None:
    provider = providers.get("azure_di")
    provider.extract(b"%PDF-1.4 receipt", "application/pdf", name="secret-name.pdf")
    method, url, body = paid.sent[0]
    assert method == "POST" and url.endswith("prebuilt-invoice:analyze?api-version=2024-11-30")
    assert body == {"base64Source": "JVBERi0xLjQgcmVjZWlwdA=="}
    assert "secret-name" not in str(paid.sent)


@pytest.mark.parametrize(
    ("answer", "error", "retry"),
    [
        (Response(503), ProviderUnavailable, True),
        (Response(429), ProviderUnavailable, True),
        (Response(401), ExtractionError, False),
    ],
)
def test_errors(answer: Response, error: type[Exception], retry: bool) -> None:
    provider = AzureProvider(FakeSession(start=answer), poll_interval=0)
    with pytest.raises(error) as raised:
        provider.extract(b"%PDF-1.4 x", "application/pdf")
    assert raised.value.retry is retry  # type: ignore[attr-defined]


def test_a_slow_analysis_times_out(settings: Any) -> None:
    settings.NUMO9_CAPTURE_AZURE_ENDPOINT = "https://di.example"
    provider = AzureProvider(
        FakeSession(polls=[Response(200, {"status": "running"})]), poll_interval=0, timeout=0
    )
    with pytest.raises(ProviderTimeout):
        provider.extract(b"%PDF-1.4 x", "application/pdf")


def shape(detail: dict[str, Any]) -> dict[str, Any]:
    return {
        "keys": sorted(detail),
        "fields": sorted(f["name"] for f in detail["fields"]),
        "field_keys": sorted({k for f in detail["fields"] for k in f}),
    }


def test_swapping_the_provider_changes_no_screen(paid: FakeSession) -> None:
    fixture = providers.get("fixture")
    assert isinstance(fixture, FixtureProvider)
    onserver_org = Organisation.objects.create(name="On server Co.")
    paid_org = Organisation.objects.create(name="Paid reader Co.")
    flag_on(paid_org)
    data = b"%PDF-1.4 the same receipt"
    fixture.prepare(data, result_of(*RECEIPT))
    details = {}
    for org in (onserver_org, paid_org):
        item = document(org, "receipt.pdf", data, store=True)
        with org_context(org):
            job = pipeline.run(pipeline.job_for(item))
            details[org.name] = item_detail(job)
        client = api(owner_of(org, f"owner@{org.pk}.ca"))
        listing = client.get(f"/api/v1/o/{org.public_id}/capture/items").json()
        assert listing["results"][0]["summary"]["total"] == "56.50"
    fixture.reset()
    a, b = details["On server Co."], details["Paid reader Co."]
    assert (a["provider"], b["provider"]) == ("fixture", "azure_di")
    assert shape(a) == shape(b)

    def values(detail: dict[str, Any]) -> dict[str, str]:
        # the tax code is each organisation's own record: compared by its key below
        return {f["name"]: f["value"] for f in detail["fields"] if f["name"] != "tax_code"}

    assert values(a) == values(b)
    assert a["tax"]["code"] == b["tax"]["code"] == "purchase.ON.standard"
    assert b["checks"] == {"totals": "ok"}

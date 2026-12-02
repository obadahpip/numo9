"""Optional paid provider: Azure AI Document Intelligence, prebuilt invoice model (E-05-T20).

Used only when the Client chose it (ADR-0012): the platform flag ``capture.paid_provider`` is on
for the organisation, the reader is configured (``NUMO9_CAPTURE_AZURE_ENDPOINT``,
``NUMO9_CAPTURE_AZURE_KEY``) and its processing region (``NUMO9_CAPTURE_AZURE_REGION``, e.g.
``eu`` for a West Europe resource) is in ``NUMO9_CAPTURE_ALLOWED_REGIONS`` — otherwise
``providers.for_organisation`` keeps the on-server engine. Sub-processor SP-09 of the
data-residency register; its fees are the Client's.

The adapter sends **only the document's bytes** (``POST {endpoint}/documentintelligence/
documentModels/prebuilt-invoice:analyze?api-version=2024-11-30`` with ``base64Source``), polls the
``Operation-Location`` it answers until ``succeeded``, and turns the result into the same
``ExtractionResult`` as the on-server engine: the words of each page with their polygons
normalised to the page, and the fields the model named (VendorName, VendorTaxId, InvoiceId,
InvoiceDate, SubTotal, TotalTax, InvoiceTotal) as candidates with the model's confidence — the
Numo9 parsers and cross-checks run on top, so **swapping the provider changes no screen**.

HTTP is through an injectable ``requests`` session (tests use a fake: no network); a timeout or a
5xx / 429 answer is retryable (``ProviderTimeout`` / ``ProviderUnavailable``), a 4xx is not.
"""

from __future__ import annotations

import base64
import time
from typing import Any

from django.conf import settings

from .base import (
    PROVIDER,
    Box,
    Candidate,
    ExtractionError,
    ExtractionResult,
    Page,
    ProviderTimeout,
    ProviderUnavailable,
    Word,
)

API_VERSION = "2024-11-30"
MODEL = "prebuilt-invoice"
#: Model field → capture field.
FIELD_MAP = {
    "VendorName": "supplier_name",
    "VendorTaxId": "supplier_bn",
    "InvoiceId": "invoice_number",
    "InvoiceDate": "date",
    "SubTotal": "subtotal",
    "TotalTax": "tax_total",
    "InvoiceTotal": "total",
}


def _setting(name: str, default: str = "") -> str:
    return str(getattr(settings, name, default) or default)


def configured() -> bool:
    return bool(_setting("NUMO9_CAPTURE_AZURE_ENDPOINT") and _setting("NUMO9_CAPTURE_AZURE_KEY"))


def _box(
    page: int, polygon: list[float] | None, size: dict[int, tuple[float, float]]
) -> Box | None:
    if not polygon or page not in size:
        return None
    width, height = size[page]
    xs, ys = polygon[0::2], polygon[1::2]
    return Box(page, min(xs) / width, min(ys) / height, max(xs) / width, max(ys) / height)


def _value(name: str, data: dict[str, Any]) -> str:
    if name in ("SubTotal", "TotalTax", "InvoiceTotal"):
        amount = (data.get("valueCurrency") or {}).get("amount")
        return f"{amount:.2f}" if isinstance(amount, int | float) else ""
    if name == "InvoiceDate":
        return str(data.get("valueDate") or "")
    if name == "VendorTaxId":
        digits = "".join(
            c for c in str(data.get("valueString") or data.get("content") or "") if c.isdigit()
        )
        return digits[:9] if len(digits) >= 9 else ""
    return str(data.get("valueString") or data.get("content") or "").strip()


def parse(result: dict[str, Any]) -> ExtractionResult:
    """Azure's ``analyzeResult`` → the provider-neutral result."""
    analyzed = result.get("analyzeResult") or {}
    pages = analyzed.get("pages") or []
    size = {int(p["pageNumber"]): (float(p["width"]), float(p["height"])) for p in pages}
    out = ExtractionResult(provider=AzureProvider.key, source=PROVIDER, quality=0.0)
    out.pages = [Page(number, w, h) for number, (w, h) in sorted(size.items())]
    scores = []
    for page in pages:
        number = int(page["pageNumber"])
        for word in page.get("words") or []:
            box = _box(number, word.get("polygon"), size)
            if box is None:
                continue
            confidence = float(word.get("confidence") or 0)
            scores.append(confidence)
            out.words.append(Word(str(word.get("content") or ""), box, confidence))
    out.quality = sum(scores) / len(scores) if scores else 0.0
    documents = analyzed.get("documents") or []
    fields = (documents[0].get("fields") if documents else None) or {}
    for azure_name, name in FIELD_MAP.items():
        data = fields.get(azure_name)
        if not data:
            continue
        value = _value(azure_name, data)
        if not value:
            continue
        region = (data.get("boundingRegions") or [{}])[0]
        out.fields[name] = Candidate(
            name,
            value,
            float(data.get("confidence") or 0),
            _box(int(region.get("pageNumber") or 1), region.get("polygon"), size),
            str(data.get("content") or "")[:300],
        )
    return out


class AzureProvider:
    key = "azure_di"

    def __init__(self, session: Any = None, *, poll_interval: float = 1.0, timeout: float = 60.0):
        self._session = session
        self.poll_interval = poll_interval
        self.timeout = timeout

    @property
    def region(self) -> str:
        return _setting("NUMO9_CAPTURE_AZURE_REGION", "unset").lower()

    @property
    def session(self) -> Any:
        if self._session is None:
            import requests

            self._session = requests.Session()
        return self._session

    def _check(self, response: Any) -> None:
        status = int(response.status_code)
        if status == 429 or status >= 500:
            raise ProviderUnavailable(f"provider answered {status}")
        if status >= 400:
            raise ExtractionError(
                f"provider answered {status}", code="capture.read.provider_refused"
            )

    def extract(self, data: bytes, mime: str, *, name: str = "") -> ExtractionResult:
        import requests

        endpoint = _setting("NUMO9_CAPTURE_AZURE_ENDPOINT").rstrip("/")
        headers = {"Ocp-Apim-Subscription-Key": _setting("NUMO9_CAPTURE_AZURE_KEY")}
        url = (
            f"{endpoint}/documentintelligence/documentModels/{MODEL}:analyze"
            f"?api-version={API_VERSION}"
        )
        try:
            started = self.session.post(
                url,
                json={"base64Source": base64.b64encode(data).decode("ascii")},
                headers=headers,
                timeout=30,
            )
            self._check(started)
            operation = started.headers.get("Operation-Location", "")
            if not operation:
                raise ProviderUnavailable("no Operation-Location")
            deadline = time.monotonic() + self.timeout
            while True:
                polled = self.session.get(operation, headers=headers, timeout=30)
                self._check(polled)
                body = polled.json()
                status = str(body.get("status", "")).lower()
                if status == "succeeded":
                    return parse(body)
                if status == "failed":
                    raise ExtractionError("analysis failed", code="capture.read.provider_failed")
                if time.monotonic() > deadline:
                    raise ProviderTimeout()
                time.sleep(self.poll_interval)
        except requests.Timeout as error:
            raise ProviderTimeout() from error
        except requests.ConnectionError as error:
            raise ProviderUnavailable(type(error).__name__) from error

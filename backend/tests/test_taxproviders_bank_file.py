"""P-06-T11 — BankBillPaymentFileProvider: a CPA 005 credit file (shared EFT service) or the
bank's CSV with the CRA / Revenu Québec as payee and the remittance reference; submitted on
download, confirmed on the person's confirmation. Acceptance: the file validates against the
CPA 005 layout (layout validator)."""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import override_settings
from freezegun import freeze_time

from numo9.eft import service as eft
from numo9.eft.models import EFTFile
from numo9.taxproviders.adapters.bank_file import BankBillPaymentFileProvider
from numo9.taxproviders.interface import (
    IdempotencyConflict,
    ProviderRefused,
    ProviderUnavailable,
    resolve_route,
)
from numo9.taxproviders.models import BankBillPaymentFile
from numo9.tenancy.context import org_context
from tests.eft_helpers import originator
from tests.item_helpers import rls_flags
from tests.taxprovider_helpers import org, request, route

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 10, 20)


@pytest.fixture(autouse=True)
def frozen() -> Iterator[None]:
    with (
        freeze_time("2026-10-20 15:00:00", tick=True),
        override_settings(NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES=True),
    ):
        yield


@pytest.fixture
def cpa(db: Any) -> Iterator[Any]:
    a = org()
    route(a, "bank_file", bank_file_format="cpa005", bank_file_originator=originator(a))
    with org_context(a):
        yield a


def test_migration_rls_and_resolution(cpa: Any) -> None:
    assert rls_flags("taxproviders_bankbillpaymentfile") == (True, True)
    resolution = resolve_route(cpa)
    assert isinstance(resolution.provider, BankBillPaymentFileProvider)
    assert resolution.provider_key == "bank_file"


def test_cpa005_file_validates_against_the_layout(cpa: Any) -> None:
    provider = BankBillPaymentFileProvider()
    payment = provider.initiate(request(cpa, payment_date=TODAY), "org:obl:123456:1")
    assert (payment.status, payment.raw_status) == ("initiated", "file_ready")
    assert payment.artifact["format"] == "cpa005" and "eft_file" in payment.artifact
    row = BankBillPaymentFile.objects.get(ref=payment.ref)
    stored = EFTFile.objects.get(pk=row.eft_file_id)
    assert (stored.source_type, stored.source_id) == ("taxproviders.bank_file", payment.ref)
    content = stored.content.encode("ascii")
    assert eft.validate(content) == []  # acceptance: CPA 005 layout validator
    decoded = eft.decode(content)
    first = next(r for r in decoded.records if r.get("type") == "C")["segments"][0]
    segment = {f["name"]: f["value"].strip() for f in first["fields"]}
    assert (first["amount_cents"], first["due_date"]) == (123456, "2026-10-20")
    assert segment["payee_name"] == "RECEIVER GENERAL"
    assert segment["cross_reference"] == "123456782RT0001"
    assert segment["sundry"] == "P20260930"
    assert segment["transaction_type"] == "430"
    assert segment["institution_id"] == "000100011"
    # the same key → the same file
    again = provider.initiate(request(cpa, payment_date=TODAY), "org:obl:123456:1")
    assert again.ref == payment.ref and EFTFile.objects.count() == 1
    with pytest.raises(IdempotencyConflict):
        provider.initiate(request(cpa, payment_date=TODAY, amount_cents=5), "org:obl:123456:1")


def test_submitted_on_download_confirmed_on_confirmation(cpa: Any) -> None:
    provider = BankBillPaymentFileProvider()
    payment = provider.initiate(request(cpa, payment_date=TODAY), "k")
    name, content = provider.download(payment.ref)
    assert name.startswith("TAX-20261020-") and content.startswith(b"A")
    assert provider.status(payment.ref).status == "submitted"
    assert EFTFile.objects.get().download_count == 1
    refused = provider.cancel(payment.ref)
    assert not refused.cancelled and "downloaded" in refused.reason
    with pytest.raises(ProviderRefused):
        provider.confirm(payment.ref, "  ")
    done = provider.confirm(payment.ref, "RBC 7731-0042")
    assert (done.status, done.confirmation_no, done.final) == ("confirmed", "RBC 7731-0042", True)
    assert provider.confirm(payment.ref, "other").confirmation_no == "RBC 7731-0042"
    with pytest.raises(ProviderRefused):
        provider.reject(payment.ref, "late")


def test_cancel_before_download_and_reject(cpa: Any) -> None:
    provider = BankBillPaymentFileProvider()
    first = provider.initiate(request(cpa, payment_date=TODAY), "k1")
    cancelled = provider.cancel(first.ref)
    assert (cancelled.cancelled, cancelled.status) == (True, "cancelled")
    with pytest.raises(ProviderRefused):
        provider.download(first.ref)
    second = provider.initiate(request(cpa, payment_date=TODAY), "k2")
    rejected = provider.reject(second.ref, "Payee account closed")
    assert (rejected.status, rejected.failure_reason) == ("failed", "Payee account closed")


def test_csv_file_in_documents(s3: str) -> None:
    a = org()
    route(a, "bank_file", bank_file_format="csv")
    with org_context(a):
        provider = BankBillPaymentFileProvider()
        payment = provider.initiate(
            request(
                a,
                payment_date=TODAY,
                obligation={"agency": "rq", "kind": "qst", "program_account": "1234567890TQ0001"},
            ),
            "k-csv",
        )
        row = BankBillPaymentFile.objects.select_related("document").get(ref=payment.ref)
        assert row.document is not None and row.eft_file_id is None
        assert (row.document.period, row.document.tags) == ("2026-09", ["tax-payment", "qst"])
        name, content = provider.download(payment.ref)
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"))))
    assert rows == [
        ["payee", "payee_account", "amount", "payment_date", "reference"],
        [
            "REVENU QUEBEC - TAXES / IMPOTS",
            "1234567890TQ0001",
            "1234.56",
            "2026-10-20",
            "1234567890TQ0001 20260930",
        ],
    ]
    assert name.endswith(".csv")


def test_refusals(cpa: Any) -> None:
    provider = BankBillPaymentFileProvider()
    with pytest.raises(ProviderRefused) as error:  # an RP account for a GST/HST payment
        provider.initiate(
            request(cpa, payment_date=TODAY, obligation={"program_account": "123456782RP0001"}),
            "k-rp",
        )
    assert error.value.code == "taxproviders.account.program"
    with (
        override_settings(NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES=False),
        pytest.raises(ProviderUnavailable) as unconfirmed,
    ):
        provider.initiate(request(cpa, payment_date=TODAY), "k-unconfirmed")
    assert unconfirmed.value.code == "taxproviders.bank_file.payee_unconfirmed"
    with pytest.raises(ProviderRefused) as past:  # a due date before today: the EFT check
        provider.initiate(request(cpa, payment_date=dt.date(2026, 10, 1)), "k-past")
    assert past.value.code.startswith("eft.")


def test_cpa005_needs_an_originator() -> None:
    a = org()
    route(a, "bank_file", bank_file_format="cpa005")
    with org_context(a), pytest.raises(ProviderUnavailable) as error:
        BankBillPaymentFileProvider().initiate(request(a, payment_date=TODAY), "k")
    assert error.value.code == "taxproviders.bank_file.originator_missing"

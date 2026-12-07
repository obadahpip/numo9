"""P-04-T11 — security review: no mandate / bank numbers stored or logged. Acceptance: grep + log
scan clean.

Covers:
- schema: no column of any online-payments table is meant for an account, transit, institution,
  routing or card number, an expiry, a security code or a fingerprint;
- source grep: no payments module logs or stores those fields (only the event scrubber names them);
- end to end — a PAD mandate set up through the public flow, the setup_intent.succeeded event with
  the payment method expanded, an automatic debit whose payment_intent.succeeded event carries the
  charge's payment_method_details, a payment_method.detached event — with every log record
  captured at DEBUG: the institution / transit numbers and the fingerprint Stripe returns appear in
  no log line, no stored Connect event payload, no mandate / payment / collection row, no audit
  event and no email; the bank name and last 4 (what the screens show) are kept.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.apps import apps
from django.db import connection
from django.test import override_settings

from numo9.audit.models import AuditEvent
from numo9.notifications.models import EmailMessage
from numo9.payments.autocollect import run_due, schedule
from numo9.payments.models import ConnectEvent, OnlinePayment, PaymentMandate
from numo9.payments.preferences import set_auto_collect
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.mandate_helpers import deliver, mandate_books, set_up_mandate
from tests.paylink_helpers import intent_event
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
FORBIDDEN = (
    "account_number",
    "transit",
    "institution",
    "routing",
    "card_number",
    "cvc",
    "cvv",
    "exp_month",
    "exp_year",
    "expiry",
    "iban",
    "fingerprint",
    "pan",
)
TRANSIT, INSTITUTION, FINGERPRINT = "86420", "975", "Zq9FINGERPRINTzz"
#: the values as they would appear in JSON or a log line (quoted / key=value), and the keys
SECRETS = (
    *(f'"{v}"' for v in (TRANSIT, INSTITUTION)),
    *(f"'{v}'" for v in (TRANSIT, INSTITUTION)),
    *(f"={v}" for v in (TRANSIT, INSTITUTION)),
    FINGERPRINT,
    "institution_number",
    "transit_number",
)
PAYMENTS = Path(__file__).resolve().parents[1] / "numo9" / "payments"


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def test_schema_has_no_raw_payment_data_columns() -> None:
    offending = []
    with connection.cursor() as cursor:
        for model in apps.get_app_config("payments").get_models():
            table = model._meta.db_table
            for column in connection.introspection.get_table_description(cursor, table):
                name = column.name
                if any(re.search(rf"(^|_){word}(_|$)", name) for word in FORBIDDEN):
                    offending.append(f"{table}.{name}")
    assert offending == []


def test_no_module_logs_or_stores_bank_fields() -> None:
    hits = []
    for path in PAYMENTS.rglob("*.py"):
        if path.name in ("events.py", "harness.py") or "migrations" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for word in ("institution_number", "transit_number", "account_number", "fingerprint"):
            if word in text:
                hits.append(f"{path.name}: {word}")
    assert hits == []


def _sensitive_payment_method(pm: str) -> None:
    details = FakeConnectGateway.payment_methods[pm]["acss_debit"]
    details.update(
        {"transit_number": TRANSIT, "institution_number": INSTITUTION, "fingerprint": FINGERPRINT}
    )


def test_end_to_end_nothing_stored_or_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    books = mandate_books()
    org = books["org"]
    mandate = set_up_mandate(books)
    _sensitive_payment_method(mandate.payment_method_id)
    pm = dict(FakeConnectGateway.payment_methods[mandate.payment_method_id])
    seti = dict(FakeConnectGateway.setup_intents[mandate.setup_intent_id], payment_method=pm)
    deliver(books, "setup_intent.succeeded", seti)
    set_auto_collect(org, True, contact=books["customer"])
    invoice = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    schedule(invoice, dt.date(2026, 6, 1))
    run_due(dt.date(2026, 6, 1))
    with org_context(org):
        payment = OnlinePayment.objects.get(invoice=invoice)
    charge = {
        "id": "ch_1",
        "balance_transaction": "txn_1",
        "payment_method_details": {"type": "acss_debit", "acss_debit": pm["acss_debit"]},
    }
    intent_event(books, payment, "succeeded", latest_charge=charge)
    deliver(books, "payment_method.detached", pm)
    with org_context(org):
        stored = {
            "events": json.dumps(list(ConnectEvent.objects.values_list("payload", flat=True))),
            "mandates": json.dumps(list(PaymentMandate.objects.values()), default=str),
            "payments": json.dumps(list(OnlinePayment.objects.values()), default=str),
            "audit": json.dumps(
                list(AuditEvent.objects.values("meta", "changes", "object_label")), default=str
            ),
            "emails": json.dumps(
                list(EmailMessage.objects.values("subject", "text_body", "html_body")), default=str
            ),
        }
        mandate.refresh_from_db()
        payment.refresh_from_db()
    stored["logs"] = caplog.text + json.dumps([r.__dict__ for r in caplog.records], default=str)
    leaks = {where: [s for s in SECRETS if s in text] for where, text in stored.items()}
    assert {where: found for where, found in leaks.items() if found} == {}
    assert (mandate.bank_name, mandate.display_last4) == ("Td Canada Trust", "6789")
    assert payment.method_detail == "Td Canada Trust •••• 6789"
    assert ConnectEvent.objects.filter(type="payment_method.detached").exists()

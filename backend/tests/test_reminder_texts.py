"""X-02-T42 — SMS/WhatsApp reminder texts in Canadian French within the 70-character UCS-2
budget, or the multipart rule.

Checked: the segment arithmetic (GSM-7 160/153, UCS-2 70/67, extension characters count twice).
French reminders are UCS-2. Each reminder text, with realistic values and a real link, is
either one segment or at most three parts, and the link is never cut. An overlong text is
shortened before the link with "…". The stub SMS channel records the French text.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.notifications.sms import MAX_SEGMENTS, fit, measure
from numo9.sales.reminder_texts import TEXTS, reminder_text

LINK = "https://app.numo9.ca/i/Xy7kQ2"
CONTEXTS: dict[str, dict[str, Any]] = {
    "en-ca": {
        "organisation": "Maple Leaf Supply",
        "number": "INV-0042-1",
        "amount_due": "$1,130.00 CAD",
        "due_date": "Jul 1, 2026",
        "days": 14,
        "link": LINK,
    },
    "fr-ca": {
        "organisation": "Érablière St-Joseph",
        "number": "INV-0042-1",
        "amount_due": "1 130,00 $ CAD",
        "due_date": "1 juill. 2026",
        "days": 14,
        "link": LINK,
    },
}


def test_segment_arithmetic() -> None:
    assert measure("a" * 160) == measure("a" * 160) and measure("a" * 160).segments == 1
    assert measure("a" * 161).segments == 2 and measure("a" * 306).segments == 2
    assert measure("é" * 160).encoding == "gsm7"  # é is in the GSM alphabet
    assert measure("ê").encoding == "ucs2" and measure("’").encoding == "ucs2"
    assert measure("ç" * 70).segments == 1 and measure("ç" * 71).segments == 2
    assert measure("ç" * 134).segments == 2 and measure("ç" * 135).segments == 3
    assert measure("€" * 80).units == 160  # extension characters take two septets


@pytest.mark.parametrize("template", sorted(TEXTS))
@pytest.mark.parametrize("language", ["en-ca", "fr-ca"])
def test_reminder_texts_fit(template: str, language: str) -> None:
    text = reminder_text(template, language, CONTEXTS[language])
    budget = measure(text)
    assert text.endswith(" " + LINK)  # the link is whole
    assert budget.single or budget.segments <= MAX_SEGMENTS, (budget, text)
    if language == "fr-ca":
        assert budget.encoding == "ucs2"
        assert "'" not in text and " :" in text
        body = text.removesuffix(" " + LINK)
        assert len(body) + 1 + len(LINK) <= MAX_SEGMENTS * 67


def test_french_due_today_text() -> None:
    text = reminder_text("invoice_reminder_due", "fr-ca", CONTEXTS["fr-ca"])
    assert text.startswith("Érablière St-Joseph : la facture INV-0042-1")
    assert "payable aujourd’hui" in text


def test_overlong_text_is_shortened_before_the_link() -> None:
    long = "Rappel : " + "très " * 80
    text = fit(long, LINK, 1)
    assert text.endswith("… " + LINK) and measure(text).segments == 1
    assert measure(fit(long, LINK)).segments == MAX_SEGMENTS


@pytest.mark.django_db
def test_stub_sms_channel_records_the_french_text() -> None:
    from types import SimpleNamespace

    from numo9.sales.reminder_channels import SMS, ReminderMessage

    class People:
        def exclude(self, **_: Any) -> Any:
            return self

        def values_list(self, *_: Any, **__: Any) -> list[str]:
            return ["514 555 0123"]

    contact = SimpleNamespace(people=People())
    invoice = SimpleNamespace(public_id="i-1")
    message = ReminderMessage(
        invoice, contact, "invoice_reminder_overdue", "fr-ca", CONTEXTS["fr-ca"]
    )
    result = SMS.send(message)
    assert result.status == "would_send" and result.recipients == ("+15145550123",)
    assert "en retard de 14 j." in result.text and result.text.endswith(LINK)

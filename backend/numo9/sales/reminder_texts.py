"""Short reminder texts for SMS and WhatsApp (X-02-T42), English and Canadian French.

One text per reminder template (D-07), filled with the reminder's values (``reminder_context``:
number, amount_due, due_date, days, organisation) and followed by the link. French follows the
house typography (no-break space before ":" and inside amounts, ’ apostrophe), so it is always
UCS-2. The budget is ``numo9.notifications.sms``: one segment (70 UCS-2 / 160 GSM-7 characters)
when it fits, otherwise at most three parts. The link is never cut; the text is shortened
before it if it has to be. ``tests/test_reminder_texts.py`` measures every text with realistic
values.
"""

from __future__ import annotations

from typing import Any

from numo9.notifications.sms import MAX_SEGMENTS, Budget, fit, measure

NB = " "

TEXTS: dict[str, dict[str, str]] = {
    "invoice_reminder_before_due": {
        "en-ca": "{organisation}: invoice {number}, {amount_due}, due {due_date}.",
        "fr-ca": "{organisation}" + NB + ": facture {number}, {amount_due}, payable le {due_date}.",
    },
    "invoice_reminder_due": {
        "en-ca": "{organisation}: invoice {number}, {amount_due}, is due today.",
        "fr-ca": "{organisation}"
        + NB
        + ": la facture {number} ({amount_due}) est payable aujourd’hui.",
    },
    "invoice_reminder_overdue": {
        "en-ca": "{organisation}: invoice {number}, {amount_due}, is {days} days overdue.",
        "fr-ca": "{organisation}"
        + NB
        + ": la facture {number} ({amount_due}) est en retard de {days} j.",
    },
    "invoice_reminder_final": {
        "en-ca": "{organisation}: final reminder, invoice {number}, {amount_due} overdue.",
        "fr-ca": "{organisation}"
        + NB
        + ": dernier rappel, facture {number}, {amount_due} en retard.",
    },
}


def reminder_text(template: str, language: str, context: dict[str, Any]) -> str:
    """The SMS/WhatsApp text of a reminder, link included, within the segment budget."""
    lang = "fr-ca" if str(language).lower().startswith("fr") else "en-ca"
    pattern = TEXTS.get(template, TEXTS["invoice_reminder_due"])[lang]
    values = {
        key: context.get(key, "")
        for key in ("organisation", "number", "amount_due", "due_date", "days")
    }
    return fit(pattern.format(**values), str(context.get("link") or ""), MAX_SEGMENTS)


def budget(text: str) -> Budget:
    return measure(text)

"""X-02-T43 — in-app notifications and push payloads in French (notification registry).

Checked: every message registered in the notification registry (all apps) has a French title
and body in fr_CA, with the same placeholders and the house typography (no-break space before
":", ’ apostrophes). A French-speaking member reads the notification centre in French even
when the event happened in an English session. The push payload is rendered in the recipient's
language and cut to lock-screen lengths.
"""

from __future__ import annotations

import importlib
import re
from typing import Any

import pytest
from django.test import Client
from django.utils import translation

from numo9.notifications import texts
from numo9.notifications.push import BODY_MAX, TITLE_MAX, push_payload
from tests.test_notifications_api import _user, notify, url

pytestmark = pytest.mark.django_db
#: Modules that register notification texts at import time.
MODULES = (
    "hrdocs.policies",
    "inventory.eoq_digest",
    "inventory.expiry",
    "inventory.reorder",
    "leave.routing",
    "ledger.notifications",
    "payments.handlers",
    "payments.pad",
    "payroll.notifications",
    "payroll.tieout",
    "people.profile_changes",
    "public_api.health",
    "remittances.status",
    "roe.reminders",
    "taxpayments.notices",
    "yearend.reminders",
)
PLACEHOLDER = re.compile(r"%\(\w+\)s")


def registry() -> dict[str, Any]:
    for module in MODULES:
        importlib.import_module(f"numo9.{module}")
    return {k: v for k, v in texts._texts.items() if not k.startswith("notifications.test.")}


def msgid(value: Any) -> str:
    with translation.override("en-ca"):
        return str(value)


def test_every_registered_notification_is_in_french() -> None:
    found = registry()
    assert len(found) >= 60
    problems: list[tuple[str, ...]] = []
    for key, text in found.items():
        for part in (text.title, text.body):
            if not part:
                continue
            english = msgid(part)
            with translation.override("fr-ca"):
                french = str(part)
            only_placeholders = not PLACEHOLDER.sub("", english).strip()
            if french == english and not only_placeholders:
                problems.append((key, english))
            if sorted(PLACEHOLDER.findall(french)) != sorted(PLACEHOLDER.findall(english)):
                problems.append((key, "placeholders", french))
            plain = PLACEHOLDER.sub("x", french)
            if "'" in plain or re.search("[^  ]:", plain):
                problems.append((key, "typography", french))
    assert not problems, problems


@pytest.fixture
def org() -> Any:
    from numo9.tenancy.models import Organisation

    return Organisation.objects.create(name="Érablière St-Joseph inc.")


def test_french_member_reads_the_centre_in_french(org: Any) -> None:
    from numo9.tenancy.models import OrganisationMember

    elise = _user("elise@erabliere.ca", locale="fr-ca")
    OrganisationMember.objects.create(organisation=org, user=elise, role="employee")
    with translation.override("en-ca"):  # the event happens in an English session
        notify(org, elise, "notifications.document.quarantined", file="facture.pdf")
    client = Client()
    client.force_login(elise)
    item = client.get(url(org)).json()["results"][0]
    assert item["title"] == "facture.pdf a été bloqué"
    assert item["body"].startswith("L’analyse antivirus a détecté une menace :")


def test_push_payload_in_the_recipients_language(org: Any) -> None:
    elise = _user("elise@erabliere.ca", locale="fr-ca")
    dana = _user("dana@refined.ca", locale="en-ca")
    job, summary = "Importation des contacts", "512 lignes importées. " * 20
    french = push_payload(notify(org, elise, job=job, summary=summary))
    english = push_payload(notify(org, dana, job=job, summary=summary))
    assert french["lang"] == "fr-ca" and english["lang"] == "en-ca"
    assert french["title"] == "Importation des contacts terminé" or "terminé" in french["title"]
    assert english["title"].endswith("finished")
    assert len(french["body"]) <= BODY_MAX and french["body"].endswith("…")
    assert len(french["title"]) <= TITLE_MAX
    assert french["link"] == "/o/x/contacts" and french["tag"]
    assert push_payload(notify(org, dana), language="fr-ca")["lang"] == "fr-ca"

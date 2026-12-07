"""Q-02-T04 — routing rules (type / province → recipients), the team notification email and the
console entry.

Acceptance (notification in Mailpit within 1 min): a lead sent to the public endpoint queues one
email per routed recipient on the high-priority queue as soon as the lead's transaction commits
(the test's mail outbox stands in for Mailpit; the Celery worker sends within seconds), once.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.urls import reverse

from numo9.audit.models import AuditEvent
from numo9.leads import notify, routing
from numo9.leads.access import can_manage, managers
from numo9.leads.models import Lead, LeadRoutingRule
from numo9.notifications.models import EmailMessage
from numo9.tenancy.checks import PLATFORM_MODELS
from tests.cms_helpers import editor_client, staff_user
from tests.leads_helpers import contact_body, make_lead, submit

pytestmark = pytest.mark.django_db


def _html(message: Any) -> str:
    return str(message.alternatives[0][0])


def _rule(name: str, recipients: list[str], **kwargs: Any) -> LeadRoutingRule:
    return LeadRoutingRule.objects.create(name=name, recipients=recipients, **kwargs)


def test_rule_is_platform_model_and_needs_recipients() -> None:
    assert "leads.LeadRoutingRule" in PLATFORM_MODELS
    with pytest.raises(IntegrityError), transaction.atomic():
        _rule("Empty", [])
    with pytest.raises(IntegrityError), transaction.atomic():
        _rule("Bad type", ["a@numo9.ca"], type="fax")


def test_most_specific_matching_rules_win() -> None:
    _rule("Everything", ["owner@numo9.ca"])
    _rule("Quebec", ["quebec@numo9.ca"], province="QC")
    _rule("Partners", ["partners@numo9.ca", "owner@numo9.ca"], type="partner")
    _rule("Partners QC", ["qc-partners@numo9.ca"], type="partner", province="QC")
    _rule("Partners QC (off)", ["old@numo9.ca"], type="partner", province="QC", active=False)
    _rule("Partners QC 2", ["QC-Partners@numo9.ca", "fr@numo9.ca"], type="partner", province="QC")
    assert routing.recipients_for(make_lead(type="partner", province="QC")) == [
        "qc-partners@numo9.ca",
        "fr@numo9.ca",
    ]
    assert routing.recipients_for(make_lead(type="partner", province="ON")) == [
        "partners@numo9.ca",
        "owner@numo9.ca",
    ]
    assert routing.recipients_for(make_lead(type="demo", province="QC")) == ["quebec@numo9.ca"]
    assert routing.recipients_for(make_lead(type="demo", province="")) == ["owner@numo9.ca"]


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca, sales@numo9.ca,inbox@numo9.ca")
def test_no_rule_falls_back_to_the_configured_inbox() -> None:
    assert routing.recipients_for(make_lead()) == ["inbox@numo9.ca", "sales@numo9.ca"]


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="")
def test_no_rule_and_no_inbox_falls_back_to_platform_owners() -> None:
    owner = staff_user("owner@numo9.ca", role="platform_owner")
    staff_user("support@numo9.ca", role="platform_support")
    staff_user("editor@numo9.ca", role="content_editor")
    assert can_manage(owner)
    assert managers() == [owner]
    assert routing.recipients_for(make_lead()) == ["owner@numo9.ca"]


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca")
def test_submitted_lead_notifies_routed_recipients_once(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    _rule("Demos", ["demos@numo9.ca", "owner@numo9.ca"], type="demo")
    with django_capture_on_commit_callbacks(execute=True):
        response = submit(
            contact_body(
                type="demo",
                company="Birch Lane Bakery Ltd.",
                province="QC",
                preferred_time="afternoon",
                utm_source="google",
                utm_medium="cpc",
                locale="fr-ca",
            )
        )
    assert response.status_code == 202
    lead = Lead.objects.get()
    assert lead.notified_at is not None
    team = [m for m in mail.outbox if m.to != ["dana@mapleleafcpa.ca"]]  # not the auto-reply
    sent = sorted(team, key=lambda m: m.to[0])
    assert [m.to for m in sent] == [["demos@numo9.ca"], ["owner@numo9.ca"]]
    message = sent[0]
    assert message.subject == "New guided demo lead: Dana Lee (Birch Lane Bakery Ltd.)"
    assert message.reply_to == ["dana@mapleleafcpa.ca"]
    assert "Quebec" in message.body and "Afternoon" in message.body
    assert "Source: google / cpc" in message.body
    assert f"/console/leads?lead={lead.public_id}" in message.body  # the console entry
    html = _html(message)
    assert "Open in the console" in html and "Birch Lane Bakery Ltd." in html
    rows = EmailMessage._base_manager.filter(kind=notify.KIND)
    assert rows.count() == 2
    assert {r.metadata["lead"] for r in rows} == {str(lead.public_id)}
    # once: a second call (retried hook, second worker) sends nothing
    with django_capture_on_commit_callbacks(execute=True):
        assert notify.notify_team(lead) == 0
    assert len(mail.outbox) == 3  # two team emails + the visitor's auto-reply (T05)
    assert len(mail_worker) == 3 and all(r.result == "sent" for r in mail_worker)
    event = AuditEvent._base_manager.get(action="leads.lead.notified")
    assert event.meta == {"recipients": 2}


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca")
def test_honeypot_lead_notifies_nobody(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        submit(contact_body(website="http://spam"))
    assert mail.outbox == []


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca")
def test_visitor_text_is_escaped_in_the_html_email(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    lead = make_lead(name="<script>x</script>", message="<b>hi</b>\nline 2")
    with django_capture_on_commit_callbacks(execute=True):
        notify.notify_team(lead)
    html = _html(mail.outbox[0])
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "&lt;b&gt;hi&lt;/b&gt;<br>line 2" in html or "&lt;b&gt;hi&lt;/b&gt;<br />line 2" in html


def test_routing_admin_only_for_leads_managers() -> None:
    url = reverse("admin:leads_leadroutingrule_changelist")
    support = editor_client(staff_user("support@numo9.ca", role="platform_support"))
    assert support.get(url).status_code == 403
    owner = editor_client(staff_user("owner@numo9.ca", role="platform_owner"))
    assert owner.get(url).status_code == 200
    response = owner.post(
        reverse("admin:leads_leadroutingrule_add"),
        {
            "name": "Partners",
            "type": "partner",
            "province": "",
            "recipients": "partners@numo9.ca,owner@numo9.ca",
            "active": "on",
        },
    )
    assert response.status_code == 302, response.content.decode()[:2000]
    rule = LeadRoutingRule.objects.get()
    assert rule.recipients == ["partners@numo9.ca", "owner@numo9.ca"]
    event = AuditEvent._base_manager.get(action="leads.routing_rule.saved")
    assert event.meta["recipients"] == ["partners@numo9.ca", "owner@numo9.ca"]

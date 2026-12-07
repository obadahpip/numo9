"""O-03-T05 — the request service: create from template, send (notify), the item state machine,
completion % and the close rule.

Acceptance: a request closes only when its required items are accepted or not applicable. Also:
items and due dates from a template; numbering; drafts editable, sent requests not; sending needs
items and an owner and emails every owner in their language; every (from, to) pair of the item
machine; staff-only moves; accepting needs a clean file and another person than the uploader;
cancel needs a reason.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from numo9.notifications.models import EmailMessage
from numo9.practice import docrequests
from numo9.practice.docrequests import ITEM_ALLOWED, STAFF_ONLY, ItemInput
from numo9.practice.models import DocumentRequestItem, DocumentRequestTemplate
from numo9.practice.request_templates import seed_templates
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import document, draft, items, sent, uploaded

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _code(error: ValidationError) -> str:
    if hasattr(error, "error_dict"):
        return str(next(iter(error.error_dict.values()))[0].code)
    return str(error.code)


def test_create_from_template_numbers_and_due_dates(w: EngagementWorld) -> None:
    seed_templates(w.firm)
    template = DocumentRequestTemplate._base_manager.get(
        practice=w.firm, seed_key="gst_hst_quarter"
    )
    request = docrequests.create_request(
        w.firm,
        w.maple,
        user=w.sam,
        template=template,
        tax_year=2026,
        period="2026-09",
        due_date=dt.date(2026, 10, 31),
        today=dt.date(2026, 10, 1),
    )
    assert request.number == "REQ-0001" and request.status == "draft"
    assert request.title == "GST/HST quarter 2026" and request.template == template
    rows = items(request)
    assert [r.position for r in rows] == [1, 2, 3, 4]
    assert rows[0].label == "Bank and credit card statements for the quarter"
    assert rows[0].label_fr == "Relevés bancaires et de carte de crédit du trimestre"
    assert {r.due_date for r in rows} == {dt.date(2026, 10, 6)}  # today + 5 days
    assert [r.required for r in rows] == [True, True, True, False]
    assert draft(w).number == "REQ-0002"
    # Kim isn't assigned to Maple & Pine.
    with pytest.raises(ValidationError) as caught:
        docrequests.create_request(w.firm, w.maple, user=w.kim, items=[ItemInput("X")])
    assert _code(caught.value) == "practice.request.not_served"
    with pytest.raises(ValidationError) as caught:
        draft(w, items=[ItemInput("  ")])
    assert _code(caught.value) == "practice.request.item_label"
    with pytest.raises(ValidationError) as caught:
        draft(w, period="2026-13")
    assert _code(caught.value) == "practice.request.period"


def test_drafts_change_sent_requests_do_not(w: EngagementWorld) -> None:
    request = draft(w)
    docrequests.replace_items(
        request, [ItemInput("Second"), ItemInput("First", required=False)], user=w.sam
    )
    assert [(r.label, r.position, r.required) for r in items(request)] == [
        ("Second", 1, True),
        ("First", 2, False),
    ]
    docrequests.send(request, user=w.sam)
    with pytest.raises(ValidationError) as caught:
        docrequests.replace_items(request, [ItemInput("Third")])
    assert _code(caught.value) == "practice.request.locked"
    with pytest.raises(ValidationError) as caught:
        docrequests.send(request, user=w.sam)
    assert _code(caught.value) == "practice.request.not_draft"


def test_send_needs_items_and_an_owner_and_emails_owners(w: EngagementWorld) -> None:
    empty = draft(w, items=[])
    with pytest.raises(ValidationError) as caught:
        docrequests.send(empty, user=w.sam)
    assert _code(caught.value) == "practice.request.no_items"
    orphan = docrequests.create_request(w.firm, w.erable, items=[ItemInput("Bank")])
    with pytest.raises(ValidationError) as caught:
        docrequests.send(orphan, user=w.admin_user)
    assert _code(caught.value) == "practice.request.no_owner"
    assert "invite the owner first" in caught.value.messages[0]

    w.ana.locale = "fr-CA"
    w.ana.save()
    request = draft(w)
    assert docrequests.send(request, user=w.sam) == [w.ana]
    request.refresh_from_db()
    assert request.status == "sent" and request.sent_by == w.sam and request.sent_at
    mail = list(EmailMessage.platform_messages.filter(kind="practice.request.sent"))
    assert [(m.to_email, m.language) for m in mail] == [("ana@mapleandpine.ca", "fr-ca")]
    assert mail[0].subject == (
        "Lakeview CPA a besoin de documents de Maple & Pine Supply Co. — Year-end 2026"
    )
    assert "- Feuillets T4" in mail[0].text_body and "d’ici le 2027-02-15" in mail[0].text_body
    assert f"/o/{w.maple.public_id}/document-requests/{request.public_id}" in mail[0].text_body


def test_every_item_move(w: EngagementWorld) -> None:
    statuses = ["pending", "uploaded", "accepted", "rejected", "na"]
    for start in statuses:
        for to in statuses:
            request = sent(w)
            item = items(request)[0]
            DocumentRequestItem._base_manager.filter(pk=item.pk).update(
                status=start, na_reason="x", review_comment="x"
            )
            item.refresh_from_db()
            if start in ("uploaded", "accepted"):
                docrequests.link_document(
                    item, document(w.maple, f"{start}-{to}.pdf", by=w.ana), user=w.ana
                )
            allowed = to in ITEM_ALLOWED[start]
            try:
                if to == "uploaded":
                    docrequests.upload_received(
                        item, document(w.maple, f"n-{start}-{to}.pdf"), user=w.ana
                    )
                elif to == "accepted":
                    docrequests.accept(item, user=w.sam)
                elif to == "rejected":
                    docrequests.reject(item, user=w.sam, comment="Page 2 missing")
                elif to == "na":
                    docrequests.mark_not_applicable(item, user=w.ana, reason="None", staff=False)
                else:
                    docrequests.reopen(item, user=w.sam)
            except ValidationError as error:
                assert not allowed, (start, to, error)
                assert error.code == "practice.request.invalid_move"
                assert error.allowed == sorted(ITEM_ALLOWED[start])  # type: ignore[attr-defined]
                item.refresh_from_db()
                assert item.status == start
            else:
                assert allowed, (start, to)
                item.refresh_from_db()
                assert item.status == to


def test_staff_only_moves_and_review_rules(w: EngagementWorld) -> None:
    assert {"accepted", "rejected", "pending"} == STAFF_ONLY
    request = sent(w)
    item = items(request)[0]
    docrequests.upload_received(item, document(w.maple, "a.pdf", clean=False), user=w.ana)
    with pytest.raises(ValidationError) as caught:
        docrequests.accept(item, user=w.sam)
    assert caught.value.code == "practice.request.not_scanned"
    uploaded(w, item, "b.pdf")
    with pytest.raises(ValidationError) as caught:
        docrequests.accept(item, user=w.ana)  # Ana uploaded it
    assert caught.value.code == "practice.request.own_upload"
    with pytest.raises(ValidationError) as caught:
        docrequests.reject(item, user=w.sam, comment=" ")
    assert _code(caught.value) == "practice.request.comment"
    with pytest.raises(ValidationError) as caught:
        docrequests.mark_not_applicable(item, user=w.ana, reason="", staff=False)
    assert _code(caught.value) == "practice.request.na_reason"
    # The client can't accept, reject or reopen through the client path.
    item.refresh_from_db()
    with pytest.raises(ValidationError) as caught:
        docrequests._check_move(item, "accepted", staff=False)
    assert caught.value.code == "practice.request.staff_only"
    rejected = docrequests.reject(item, user=w.sam, comment="Page 2 missing")
    assert rejected.review_comment == "Page 2 missing" and rejected.reviewed_by == w.sam
    again, upload, created = uploaded(w, item, "c.pdf")
    assert again.status == "uploaded" and again.review_comment == "" and upload.version == 3


def test_close_rule_and_progress(w: EngagementWorld) -> None:
    request = sent(w)
    t4, bank, assets = items(request)
    assert docrequests.progress(request)["percent"] == 0
    uploaded(w, t4, "t4.pdf")
    docrequests.accept(t4, user=w.sam)
    request.refresh_from_db()
    assert request.status == "sent"
    assert docrequests.progress(request) == {
        "total": 3,
        "required": 2,
        "done": 1,
        "required_done": 1,
        "percent": 50,
        "pending": 2,
        "uploaded": 0,
        "accepted": 1,
        "rejected": 0,
        "na": 0,
    }
    uploaded(w, bank, "bank.pdf")
    request.refresh_from_db()
    assert request.status == "sent"  # uploaded is not accepted
    docrequests.mark_not_applicable(bank, user=w.sam, reason="No bank account", staff=True)
    request.refresh_from_db()
    # Required items accepted / not applicable → completed (the optional one still pending).
    assert request.status == "completed" and request.completed_at is not None
    assert docrequests.progress(request)["percent"] == 100
    with pytest.raises(ValidationError) as caught:
        uploaded(w, assets, "late.pdf")
    assert caught.value.code == "practice.request.closed"


def test_optional_only_request_closes_when_every_item_is_done(w: EngagementWorld) -> None:
    request = sent(w, items=[ItemInput("A", required=False), ItemInput("B", required=False)])
    a, b = items(request)
    docrequests.mark_not_applicable(a, user=w.ana, reason="n/a", staff=False)
    request.refresh_from_db()
    assert request.status == "sent" and docrequests.progress(request)["percent"] == 50
    docrequests.mark_not_applicable(b, user=w.ana, reason="n/a", staff=False)
    request.refresh_from_db()
    assert request.status == "completed"


def test_cancel(w: EngagementWorld) -> None:
    request = sent(w)
    with pytest.raises(ValidationError) as caught:
        docrequests.cancel(request, user=w.sam, reason="")
    assert _code(caught.value) == "practice.request.reason"
    docrequests.cancel(request, user=w.sam, reason="Client left")
    request.refresh_from_db()
    assert request.status == "cancelled" and request.cancelled_reason == "Client left"
    with pytest.raises(ValidationError) as caught:
        docrequests.cancel(request, user=w.sam, reason="again")
    assert _code(caught.value) == "practice.request.closed"
    with pytest.raises(ValidationError) as caught:
        uploaded(w, items(request)[0])
    assert caught.value.code == "practice.request.closed"

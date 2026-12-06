"""Q-03-T11 — role content_editor (platform level) + audit.

Acceptance: a non-editor gets 403 — platform staff without the content-editor role (platform
support included) can't open any CMS screen; the Content editor and the Platform owner can; every
editing action is in the audit log with the editor as actor.
"""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse
from PIL import Image

from numo9.audit.models import AuditEvent
from numo9.rbac.resolver import has_platform_perm
from numo9.rbac.system_roles import system_role
from numo9.website_cms import media, revisions, services
from numo9.website_cms.access import can_edit
from numo9.website_cms.models import Page
from tests.cms_helpers import editor_client, example, page_with_revision, staff_user

pytestmark = pytest.mark.django_db

SCREENS = (
    "admin:website_cms_page_changelist",
    "admin:website_cms_page_add",
    "admin:website_cms_blogpost_changelist",
    "admin:website_cms_faqitem_changelist",
    "admin:website_cms_mediaasset_changelist",
)


def test_role_and_permission() -> None:
    role = system_role("platform", "content_editor")
    assert role.permission_keys() == frozenset({"platform.cms.edit"})
    assert "platform.cms.edit" in system_role("platform", "platform_owner").permission_keys()
    assert "platform.cms.edit" not in system_role("platform", "platform_support").permission_keys()
    assert has_platform_perm(staff_user("e@numo9.ca"), "platform.cms.edit")


@pytest.mark.parametrize("role", [None, "platform_support"])
def test_non_editor_gets_403(role: str | None) -> None:
    page = Page.objects.create(key="pricing")
    person = staff_user(f"{role or 'staff'}@numo9.ca", role=role)
    assert not can_edit(person)
    browser = editor_client(person)
    for name in SCREENS:
        assert browser.get(reverse(name)).status_code == 403, name
    for url in (
        reverse("admin:website_cms_page_change", args=[page.pk]),
        reverse("admin:website_cms_page_locale", args=[page.pk, "en-ca"]),
        reverse("admin:website_cms_page_history", args=[page.pk, "en-ca"]),
    ):
        assert browser.get(url).status_code == 403, url
    posted = browser.post(
        reverse("admin:website_cms_page_locale", args=[page.pk, "en-ca"]), {"action": "save"}
    )
    assert posted.status_code == 403
    assert "Website CMS" not in browser.get(reverse("admin:index")).content.decode()


@pytest.mark.parametrize("role", ["content_editor", "platform_owner"])
def test_editors_get_in(role: str) -> None:
    browser = editor_client(staff_user(f"{role}@numo9.ca", role=role))
    for name in SCREENS:
        assert browser.get(reverse(name)).status_code == 200, name
    assert "Website CMS" in browser.get(reverse("admin:index")).content.decode()


def test_inactive_or_non_staff_editor_refused() -> None:
    person = staff_user("gone@numo9.ca")
    person.is_staff = False
    assert not can_edit(person)
    person.is_staff, person.is_active = True, False
    assert not can_edit(person)


def events(action: str) -> list[Any]:
    return list(AuditEvent._base_manager.filter(action=action).order_by("created_at"))


def test_editing_actions_are_audited(s3: str) -> None:
    editor = staff_user("writer@numo9.ca")
    page = services.create_page("pricing", user=editor)
    first = page_with_revision(page_blocks=[example("cta")], user=editor, note="First draft")
    page_with_revision(page_blocks=[example("hero")], user=editor)
    loc = first.page_locale
    services.publish(loc, user=editor)
    revisions.rollback(loc, 1, user=editor)
    services.unpublish(loc, user=editor)
    out = io.BytesIO()
    Image.new("RGB", (10, 10)).save(out, "PNG")
    media.upload(out.getvalue(), "logo.png", alt_text_en="Logo", user=editor)

    [created] = events("cms.page.created")
    assert created.organisation_id is None and created.actor_user_id == editor.pk
    assert created.object_type == "website_cms.Page" and created.object_label == "pricing"
    saved = events("cms.page.saved")
    assert [e.meta["version"] for e in saved] == [1, 2, 3]
    assert saved[0].meta["note"] == "First draft" and saved[2].meta["restored_from"] == 1
    assert all(e.actor_user_id == editor.pk for e in saved)
    [published] = events("cms.page.published")
    assert published.meta == {"locale": "en-ca", "version": 2, "scheduled": False}
    assert len(events("cms.page.unpublished")) == 1
    [uploaded] = events("cms.media.uploaded")
    assert uploaded.meta == {"size": uploaded.meta["size"], "width": 10, "height": 10}
    assert page.pk


def test_admin_actions_are_audited() -> None:
    browser: Client = editor_client(staff_user("admin-writer@numo9.ca"))
    browser.post(reverse("admin:website_cms_page_add"), {"key": "about", "kind": "standard"})
    browser.post(
        reverse("admin:website_cms_faqitem_add"),
        {
            "locale": "en-ca",
            "topic": "pricing",
            "question": "Do accountants pay?",
            "answer": "<p>No.</p>",
            "position": "1",
            "status": "published",
            "translation_key": "0b7d2c1e-5f3a-4e8b-9c6d-1a2b3c4d5e6f",
        },
    )
    assert events("cms.page.created")[0].actor_label
    assert events("cms.faq.saved")[0].meta == {"status": "published"}

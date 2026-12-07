"""Q-03-T14 — deliverable acceptance: pages are editable without a deploy.

End to end through the real admin screens and the public content API: a content editor creates a
page, fills its blocks, saves (a draft nobody sees), previews it, publishes it (the public API
serves it, the website is told to revalidate), changes it again, publishes, rolls back — all as
data, no code change or deploy; a non-editor can do none of it.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from numo9.website_cms import editor, preview, revalidation
from numo9.website_cms.models import Page, PageLocale
from tests.cms_helpers import editor_client, example, staff_user

pytestmark = pytest.mark.django_db
PUBLIC = "/api/public/v1/cms/pages/en-ca/spring-offer/"


def body(rows: list[dict[str, Any]], **header: str) -> dict[str, Any]:
    data: dict[str, Any] = {"slug": "spring-offer", "title": "Spring offer", **header}
    prefixes = []
    for n, block in enumerate(rows, start=1):
        prefixes.append(f"b{n}")
        for key, value in editor.initial(block).items():
            if value is True:
                data[f"b{n}-{key}"] = "on"
            elif value is not False:
                data[f"b{n}-{key}"] = value
    data["block_prefixes"] = ",".join(prefixes)
    return data


def test_pages_are_editable_without_a_deploy(
    settings: Any, sent: list[dict[str, Any]], django_capture_on_commit_callbacks: Any
) -> None:
    settings.NUMO9_CMS_REVALIDATE_SECRET = "acceptance-secret"  # noqa: S105 — test value
    browser = editor_client(staff_user("content@numo9.ca"))
    anon = Client()

    # 1. a new page, written in the editor: saved as a draft nobody sees
    browser.post(reverse("admin:website_cms_page_add"), {"key": "spring-offer", "kind": "landing"})
    page = Page.objects.get(key="spring-offer")
    url = reverse("admin:website_cms_page_locale", args=[page.pk, "en-ca"])
    first = [example("hero", heading="Spring into clean books"), example("cta")]
    browser.post(url, {**body(first), "action": "save"})
    assert anon.get(PUBLIC).status_code == 404

    # 2. the editor previews the draft
    loc = PageLocale.objects.get(page=page, locale="en-ca")
    previewed = anon.get("/api/public/v1/cms/preview/", {"token": preview.make_token(loc)})
    assert previewed.json()["blocks"][0]["data"]["heading"] == "Spring into clean books"

    # 3. publish: the public API serves it and the website is told to revalidate
    with django_capture_on_commit_callbacks(execute=True):
        browser.post(url, {"action": "publish"})
    live = anon.get(PUBLIC).json()
    assert live["version"] == 1 and live["title"] == "Spring offer"
    assert [m for m in sent if m["task"] == revalidation.TASK_NAME]

    # 4. change the page (new heading, a block added) and publish again
    second = [
        example("hero", heading="Spring into clean books — 2027"),
        example("rich_text", html="<p>Offer ends May 31.<script>x()</script></p>"),
        example("cta"),
    ]
    with django_capture_on_commit_callbacks(execute=True):
        browser.post(url, {**body(second, note="2027 offer"), "action": "save_publish"})
    live = anon.get(PUBLIC).json()
    assert live["version"] == 2
    assert live["blocks"][0]["data"]["heading"] == "Spring into clean books — 2027"
    assert live["blocks"][1]["data"]["html"] == "<p>Offer ends May 31.</p>"

    # 5. roll back to version 1 and publish it: the public API shows the first text again
    browser.post(reverse("admin:website_cms_page_rollback", args=[page.pk, "en-ca", 1]))
    with django_capture_on_commit_callbacks(execute=True):
        browser.post(url, {"action": "publish"})
    live = anon.get(PUBLIC).json()
    assert live["version"] == 3
    assert live["blocks"][0]["data"]["heading"] == "Spring into clean books"

    # 6. someone without the content-editor role can't change anything
    outsider = editor_client(staff_user("support@numo9.ca", role="platform_support"))
    assert outsider.post(url, {**body(first), "action": "save"}).status_code == 403
    assert anon.get(PUBLIC).json()["version"] == 3

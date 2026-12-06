"""Helpers of the website CMS tests (Q-03)."""

from __future__ import annotations

import copy
from typing import Any

from django.test import Client

from numo9.accounts.models import User
from numo9.rbac.models import Role, RoleAssignment, RoleScope
from numo9.website_cms import blocks, services
from numo9.website_cms.models import Page, PageRevision
from tests.workspace_helpers import user


def example(block_type: str, **data: Any) -> dict[str, Any]:
    """The schema's example block of ``block_type`` with ``data`` overrides."""
    block: dict[str, Any] = copy.deepcopy(blocks.block_schema(block_type)["examples"][0])
    block["data"].update(data)
    return block


def staff_user(email: str = "editor@numo9.ca", role: str | None = "content_editor") -> User:
    """Platform staff (``is_staff``) with a platform role — the content editor by default."""
    person = user(email, is_staff=True)
    if role:
        RoleAssignment.objects.create(
            user=person, role=Role.objects.get(scope=RoleScope.PLATFORM, key=role)
        )
    return person


def editor_client(person: User | None = None) -> Client:
    browser = Client()
    browser.force_login(person or staff_user())
    return browser


def page_with_revision(
    key: str = "pricing",
    locale: str = "en-ca",
    slug: str = "pricing",
    title: str = "Pricing",
    page_blocks: list[dict[str, Any]] | None = None,
    **kwargs: Any,
) -> PageRevision:
    page = Page.objects.filter(key=key).first() or services.create_page(key)
    return services.save_revision(
        page,
        locale,
        slug=slug,
        title=title,
        blocks=[example("hero"), example("cta")] if page_blocks is None else page_blocks,
        **kwargs,
    )

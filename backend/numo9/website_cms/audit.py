"""Audit events of the website CMS (Q-03-T11): platform events (no organisation).

Every change an editor makes is written to the append-only audit log (A-04) with the editor as
actor: ``cms.page.created``, ``cms.page.saved`` (language, version, note, restored version),
``cms.page.published`` (version; ``scheduled: true`` when the scheduler did it, actor = system),
``cms.page.scheduled`` (time), ``cms.page.unscheduled``, ``cms.page.unpublished``,
``cms.media.uploaded``, ``cms.media.updated`` (alt text before / after), ``cms.media.archived``,
``cms.blog.saved`` / ``cms.blog.published``, ``cms.faq.saved``. The platform audit view filters
them with ``?scope=cms``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.db import models

#: Record types of the CMS audit history (``?scope=cms``).
CMS_AUDIT_TYPES = (
    "website_cms.Page",
    "website_cms.PageLocale",
    "website_cms.MediaAsset",
    "website_cms.BlogPost",
    "website_cms.FAQItem",
)


def log(
    action: str,
    obj: models.Model,
    *,
    user: Any = None,
    changes: Mapping[str, Any] | None = None,
    meta: Mapping[str, Any] | None = None,
) -> None:
    from numo9.audit.service import record

    record(action, obj=obj, organisation=None, changes=changes, meta=meta, actor=user)

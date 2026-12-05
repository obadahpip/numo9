"""Draft watermark and published freeze (K-06-T07).

Every generated run is a **draft**: its PDF carries "Draft — not for distribution" on every page
(``rendering.render_pack_pdf(draft=True)``, K-06-T06).

``publish(run, user)`` — only a run that succeeded and is still a draft
(``packs.run.not_ready`` / ``packs.run.published``), whose organisation has its legal name
(gap #55). The PDF is rendered again **from the run's stored content** — the ledger snapshot taken
when it was generated, never the ledger — without the watermark, stored as a new file, and the run
becomes Published with who and when. From then on the run is **frozen** (``PackRun.save`` /
``delete`` raise ``PackFrozen``): its file and figures never change, whatever is posted later.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import PackFrozen, PackRun, RunState, RunStatus


class PublishRefused(ValidationError):
    pass


def publish(run: PackRun, user: Any = None) -> PackRun:
    from numo9.orgsettings.service import get_settings

    from .generator import store
    from .rendering import page_count, render_pack_pdf

    with org_context(run.organisation), transaction.atomic():
        locked: PackRun = PackRun._base_manager.select_for_update().get(pk=run.pk)
        if locked.state == RunState.PUBLISHED:
            raise PackFrozen()
        if locked.status != RunStatus.SUCCEEDED or not locked.content:
            raise PublishRefused(
                _("Only a pack that was generated successfully can be published."),
                code="packs.run.not_ready",
            )
        if not (get_settings(locked.organisation).legal_name or "").strip():
            raise PublishRefused(
                _("The organisation's legal name is missing: add it before publishing."),
                code="packs.legal_name_required",
            )
        content: dict[str, Any] = locked.content
        pdf = render_pack_pdf(
            content, locked.options or {}, draft=False, language=content.get("language", "en-ca")
        )
        store(locked, pdf)
        locked.page_count = page_count(pdf)
        locked.state = RunState.PUBLISHED
        locked.published_at = timezone.now()
        locked.published_by = user if getattr(user, "is_authenticated", False) else None
        locked.save()
        return locked

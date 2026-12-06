"""Developer sandboxes (W-01-T29, [EXTRA E9]).

``create_sandbox(developer, created_from)`` gives a developer a private organisation to code
against without touching real books: a **demo organisation cloned from the U-07 seed**
(``numo9.demo.cloning.create_demo`` — a database copy of the prebuilt template, seconds, not a
re-seed), the developer as its owner, an ``ApiSandbox`` row marking it, and a **test-mode** key
(``n9_test_…``) with every scope. Test keys work only on sandbox organisations and live keys never
do (``auth.mode_allowed``). One sandbox per developer: asking again returns the existing one (a
purged one is replaced). API calls keep the demo alive (``numo9.demo.purge.touch``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction

from .scopes import SCOPES


def is_sandbox(organisation: Any) -> bool:
    """A developer sandbox: test-mode keys work there and only there (ADR-0019)."""
    if organisation is None or getattr(organisation, "pk", None) is None:
        return False
    cached = getattr(organisation, "_numo9_api_sandbox", None)
    if cached is None:
        from .models import ApiSandbox

        cached = ApiSandbox.objects.filter(organisation_id=organisation.pk).exists()
        organisation._numo9_api_sandbox = cached
    return bool(cached)


@dataclass(frozen=True)
class Sandbox:
    organisation: Any
    record: Any
    key: Any = None
    plain_key: str | None = None  # only when the key was just issued
    created: bool = False


def sandbox_of(developer: Any) -> Any:
    from numo9.tenancy.models import OrganisationStatus

    from .models import ApiSandbox

    return (
        ApiSandbox.objects.select_related("organisation")
        .filter(developer=developer, organisation__is_demo=True)
        .exclude(organisation__status=OrganisationStatus.CANCELLED)
        .order_by("-created_at")
        .first()
    )


def create_sandbox(developer: Any, created_from: Any = None) -> Sandbox:
    """The developer's sandbox, created when missing (module docstring)."""
    from numo9.demo.cloning import create_demo
    from numo9.tenancy.models import OrganisationMember, OrganisationRole

    from .models import ApiKey, ApiSandbox, KeyMode

    existing = sandbox_of(developer)
    if existing is not None:
        return Sandbox(existing.organisation, existing)
    label = (getattr(developer, "name", "") or developer.email).strip()
    organisation = create_demo(name=f"{label} — API sandbox"[:200])
    with transaction.atomic():
        OrganisationMember.objects.create(
            organisation=organisation, user=developer, role=OrganisationRole.OWNER
        )
        record = ApiSandbox.objects.create(
            organisation=organisation, developer=developer, created_from=created_from
        )
        organisation._numo9_api_sandbox = True  # type: ignore[attr-defined]
        from numo9.tenancy.context import org_context

        with org_context(organisation):
            key, plain = ApiKey.issue(
                organisation,
                name="Sandbox key",
                scopes=sorted(SCOPES),
                mode=KeyMode.TEST,
                created_by=developer,
            )
    return Sandbox(organisation, record, key, plain, created=True)

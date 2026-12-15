"""W-02-T30 — property test (Hypothesis, 1,000 runs) of install / uninstall / upgrade sequences.

For random sequences of: install, uninstall, approve a new version with a random scope set,
accept the pending upgrade, suspend, resume — after every step:

1. an installed (or suspended) installation's granted scopes are exactly its consented version's
   scopes, and its OAuth client holds exactly those (tokens are capped at the client's scopes);
2. a pending upgrade asks for scopes outside the granted ones (anything within is applied at once);
3. after an uninstall no access or refresh token of the app's clients is alive, and the client is
   disabled;
4. at most one installation per organisation and app is not uninstalled; history rows are kept.
"""

from __future__ import annotations

import itertools
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from oauth2_provider.models import AccessToken, RefreshToken

from numo9.accounts.models import User
from numo9.companion_apps import killswitch, services, upgrades
from numo9.companion_apps.models import AppInstallation, CompanionApp, InstallStatus
from numo9.companion_apps.registry import register
from numo9.i18n.errors import CatalogueError
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole
from tests.companion_app_helpers import manifest

pytestmark = pytest.mark.django_db

POOL = ["accounting:read", "tax:read", "payroll:read", "inventory:read", "accounting:write"]
COUNTER = itertools.count(1)
OPS = st.sampled_from(["install", "uninstall", "upgrade", "accept", "suspend", "resume"])
SCOPE_SETS = st.sets(st.sampled_from(POOL), min_size=1, max_size=len(POOL))


def _manifest(key: str, version: str, scopes: set[str]) -> dict[str, object]:
    writes = any(s.endswith(":write") for s in scopes)
    return manifest(
        key=key,
        product_key=f"app.{key}",
        version=version,
        scopes=sorted(scopes),
        feature_keys=[f"app.{key}.data.write"] if writes else [],
        name={"en": f"Probe {key}", "fr": f"Sonde {key}"},
    )


def _token(installation: AppInstallation, user: User) -> None:
    """A live access + refresh token of the installation's client (what an app would hold)."""
    app = installation.oauth_application
    access = AccessToken.objects.create(
        application=app,
        token=f"p-{uuid.uuid4().hex}",
        expires=timezone.now() + timedelta(hours=1),
        scope=" ".join(POOL),
    )
    RefreshToken.objects.create(
        application=app, user=user, token=f"r-{uuid.uuid4().hex}", access_token=access
    )


def _check(org: Organisation, app: CompanionApp, clients: list[int]) -> None:
    with org_context(org):
        rows = list(
            AppInstallation.objects.filter(app=app).select_related(
                "app_version", "pending_version", "oauth_client"
            )
        )
    active = [r for r in rows if r.status != InstallStatus.UNINSTALLED]
    assert len(active) <= 1
    for row in active:
        assert sorted(row.granted_scopes) == sorted(row.app_version.scopes)
        assert row.oauth_client is not None and row.oauth_client.disabled_at is None
        assert sorted(row.oauth_client.scopes) == sorted(row.granted_scopes)
        if row.pending_version is not None:
            assert not set(row.pending_version.scopes) <= set(row.granted_scopes)
    for row in rows:
        if row.status == InstallStatus.UNINSTALLED:
            assert row.oauth_application_id is None and row.client_secret == ""
            if row.oauth_client is not None:
                assert row.oauth_client.disabled_at is not None
    live = {r.oauth_application_id for r in active}
    dead = [pk for pk in clients if pk not in live]
    assert not AccessToken.objects.filter(application_id__in=dead).exists()
    assert not RefreshToken.objects.filter(application_id__in=dead, revoked__isnull=True).exists()


@settings(
    max_examples=1000,
    deadline=None,
    database=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)
@given(first=SCOPE_SETS, steps=st.lists(st.tuples(OPS, SCOPE_SETS), min_size=1, max_size=7))
def test_granted_scopes_follow_the_consented_version_and_uninstall_kills_tokens(
    first: set[str], steps: list[tuple[str, set[str]]]
) -> None:
    n = next(COUNTER)
    key = f"p{n}"
    register(_manifest(key, "1.0.0", first), approve=True)
    app = CompanionApp.objects.get(key=key)
    org = Organisation.objects.create(name=f"Property {n}")
    owner = User.objects.create_user(email=f"owner{n}@prop.ca", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role=OrganisationRole.OWNER)
    clients: list[int] = []
    minor = 0
    for op, scopes in steps:
        current = services.current_installation(org, app)
        try:
            if op == "install":
                version = app.latest_approved()
                assert version is not None
                row, created = services.install(org, key, user=owner, consent=list(version.scopes))
                if created:
                    clients.append(int(row.oauth_application_id or 0))
                    _token(row, owner)
            elif op == "uninstall":
                services.uninstall(org, key, user=owner)
            elif op == "upgrade":
                minor += 1
                register(_manifest(key, f"1.{minor}.0", scopes), approve=True)
            elif op == "accept" and current is not None and current.pending_version is not None:
                upgrades.accept_upgrade(
                    org, key, user=owner, consent=list(current.pending_version.scopes)
                )
            elif op == "suspend":
                killswitch.suspend(org, key, user=owner)
            elif op == "resume":
                killswitch.resume(org, key, user=owner)
        except CatalogueError:
            pass  # a refused step (nothing installed, nothing pending…) changes nothing
        app.refresh_from_db()
        _check(org, app, clients)

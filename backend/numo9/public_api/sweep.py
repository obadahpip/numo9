"""Tenant sweep of the public API (W-01-T08), run by ``manage.py public_api_sweep``.

The A-01-T09 sweep covers routes with an organisation in the URL; public routes carry none —
the credential names the organisation — so they get this variant. For every route under
``/api/public/v1/`` that needs a credential:

1. a row of the view's model (``queryset`` / serializer model, filled by the A-01 sweep factories)
   is created in **Org 1** and in **Org 2**;
2. with a credential of **Org 2** — an API key holding every scope, and a client-credentials OAuth
   token holding every scope — every verb is sent:
   - to the URL with **Org 1's** object id (when the route has one) → must be ``404`` (``405``
     accepted: the verb doesn't exist);
   - to the URL without an object id (lists, creates) → the response must not contain Org 1's
     row id anywhere;
3. the same URL with **Org 2's** own object must answer something other than 404 for at least
   one verb — otherwise the URL was built wrongly and steps 1–2 proved nothing.

Both organisations have no subscription, so the trial gives them every product: no 402 hides a
leak. Everything runs in one transaction that is rolled back.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from django.apps import apps
from django.conf import settings
from django.db import transaction
from django.test import Client
from django.test.utils import override_settings

from numo9.rbac.drf import AUTHENTICATED, PUBLIC, declared_permission
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole
from numo9.tenancy.sweep import (
    SAFE_STATUSES,
    VERBS,
    Endpoint,
    build_path,
    iter_endpoints,
    make_row,
    view_model,
)

from .scopes import SCOPES

PREFIX = "api/public/v1/"


@dataclass
class Result:
    route: str
    credential: str = ""
    statuses: dict[str, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    skipped: str = ""

    @property
    def ok(self) -> bool:
        return not self.problems


def _needs_credential(endpoint: Endpoint) -> bool:
    cls = endpoint.view_class
    if cls is None:
        return False
    for verb in VERBS:
        if hasattr(cls, verb) and declared_permission(cls, verb) not in (PUBLIC, AUTHENTICATED):
            return True
    return False


def public_endpoints(urlconf: str | None = None) -> list[Endpoint]:
    return [
        e for e in iter_endpoints(urlconf) if e.route.startswith(PREFIX) and _needs_credential(e)
    ]


def _values(endpoint: Endpoint, obj: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    for name in endpoint.groups:
        if obj is not None and name in ("pk", "id"):
            values[name] = str(obj.pk)
        elif obj is not None and hasattr(obj, name):
            value = getattr(obj, name)
            if value in (None, ""):  # e.g. an external id the factory left empty
                value = f"sweep-{uuid.uuid4().hex[:12]}"
                type(obj)._base_manager.filter(pk=obj.pk).update(**{name: value})
                setattr(obj, name, value)
            values[name] = str(value)
        elif obj is not None and name in ("public_id", "uuid"):
            values[name] = str(obj.public_id)
        else:
            values[name] = str(uuid.uuid4())
    return values


def _call(client: Client, verb: str, path: str, headers: dict[str, str]) -> Any:
    if verb in ("post", "put", "patch"):
        return getattr(client, verb)(path, {}, content_type="application/json", headers=headers)
    return getattr(client, verb)(path, headers=headers)


def _credentials(org2: Organisation, user: Any) -> dict[str, dict[str, str]]:
    from django.utils import timezone
    from oauth2_provider.models import AccessToken

    from . import oauth
    from .models import ApiKey, GrantKind

    every = list(SCOPES)
    with org_context(org2):
        _key, plain = ApiKey.issue(org2, name="Sweep", scopes=every, created_by=user)
        client, _secret = oauth.register(
            org2,
            name="Sweep app",
            grant=GrantKind.CLIENT_CREDENTIALS,
            scopes=every,
            created_by=user,
        )
    token = AccessToken.objects.create(
        application=client.application,
        token=f"sweep-{uuid.uuid4().hex}",
        expires=timezone.now() + timedelta(hours=1),
        scope=" ".join(every),
    )
    return {
        "api_key": {"Authorization": f"Bearer {plain}"},
        "oauth": {"Authorization": f"Bearer {token.token}"},
    }


def _sweep(
    endpoint: Endpoint,
    client: Client,
    org1: Organisation,
    org2: Organisation,
    credential: str,
    headers: dict[str, str],
) -> Result:
    result = Result(route=endpoint.display, credential=credential)
    model = view_model(endpoint)
    try:
        with org_context(org1):
            row1 = make_row(model, org1) if model else None
        with org_context(org2):
            row2 = make_row(model, org2) if model else None
    except ValueError as exc:
        result.problems.append(str(exc))
        return result
    # Upsert routes (``sweep_upsert``) take a key of the caller's own namespace, not an object:
    # they must never reveal or touch the other organisation's row (checked like a list).
    has_object = bool(endpoint.groups) and not getattr(endpoint.view_class, "sweep_upsert", False)
    foreign = build_path(endpoint, _values(endpoint, row1))
    own = build_path(endpoint, _values(endpoint, row2))
    if foreign is None or own is None:
        result.problems.append("URL could not be built from the pattern")
        return result
    marker = str(row1.public_id) if row1 is not None else None
    for verb in VERBS:
        response = _call(client, verb, foreign, headers)
        result.statuses[f"org1:{verb.upper()}"] = str(response.status_code)
        if has_object and row1 is not None:
            if response.status_code not in SAFE_STATUSES:
                result.problems.append(
                    f"{verb.upper()} {foreign} with Org 2's {credential} → "
                    f"{response.status_code}, expected 404"
                )
        elif marker and marker in response.content.decode(errors="replace"):
            result.problems.append(
                f"{verb.upper()} {foreign} with Org 2's {credential} returned Org 1's row"
            )
    if row1 is not None and getattr(endpoint.view_class, "sweep_upsert", False):
        fresh = type(row1)._base_manager.get(pk=row1.pk)
        if getattr(fresh, "updated_at", None) != getattr(row1, "updated_at", None):
            result.problems.append(f"{foreign} with Org 2's {credential} changed Org 1's row")
    if has_object:
        own_statuses = {v: _call(client, v, own, headers).status_code for v in VERBS}
        result.statuses.update({f"own:{v.upper()}": str(s) for v, s in own_statuses.items()})
        if all(s == 404 for s in own_statuses.values()):
            result.problems.append(
                f"{own} answers 404 to every verb even for its own organisation — the sweep "
                "cannot reach this endpoint"
            )
    return result


class _Rollback(Exception):
    pass


def run_public_sweep(urlconf: str | None = None) -> list[Result]:
    results: list[Result] = []
    user_model = apps.get_model(settings.AUTH_USER_MODEL)
    with override_settings(ROOT_URLCONF=urlconf or settings.ROOT_URLCONF, ALLOWED_HOSTS=["*"]):
        try:
            with transaction.atomic():
                org1 = Organisation.objects.create(name="Public Sweep Org 1")
                org2 = Organisation.objects.create(name="Public Sweep Org 2")
                user = user_model.objects.create_user(
                    f"public-sweep-{uuid.uuid4().hex}@example.invalid", name="Sweep"
                )
                OrganisationMember.objects.create(
                    organisation=org2, user=user, role=OrganisationRole.OWNER
                )
                credentials = _credentials(org2, user)
                client = Client(raise_request_exception=False)
                for endpoint in public_endpoints(urlconf):
                    for credential, headers in credentials.items():
                        results.append(_sweep(endpoint, client, org1, org2, credential, headers))
                raise _Rollback
        except _Rollback:
            pass
    return results

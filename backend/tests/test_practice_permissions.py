"""O-01-T06 — permissions ``practice.services.view`` / ``.manage`` and feature keys
``practice.services.read`` / ``.write`` (always on for practices).

Acceptance: the undeclared-permission CI check passes (``permission_check`` /
``check_feature_keys``, run in the commit's gates); here: both permissions are in the catalogue
with practice scope and the system roles get the right ones; the feature keys are seeded in the
free Practice set; a practice-level endpoint (no organisation) declaring a ``practice.*`` key is
never gated, while another product's key still answers 402 without an organisation.
"""

from __future__ import annotations

import pytest
from rest_framework.exceptions import APIException
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from numo9.catalogue.drf import RequiresFeature
from numo9.catalogue.models import FeatureKey
from numo9.practice.permissions import SERVICES_MANAGE, SERVICES_VIEW
from numo9.rbac.catalogue import Scope, catalogue
from numo9.rbac.system_roles import SYSTEM_ROLES

pytestmark = pytest.mark.django_db


def _role(key: str) -> frozenset[str]:
    return next(
        r for r in SYSTEM_ROLES if r.scope == Scope.PRACTICE and r.key == key
    ).permission_keys()


def test_permissions_are_declared_with_practice_scope() -> None:
    for permission in (SERVICES_VIEW, SERVICES_MANAGE):
        assert catalogue.get(permission.key) is permission
        assert permission.scope == Scope.PRACTICE and permission.module == "practice"
    assert SERVICES_VIEW.read_only and not SERVICES_MANAGE.read_only


@pytest.mark.parametrize(
    ("role", "view", "manage"),
    [
        ("practice_admin", True, True),
        ("accountant", True, False),
        ("reviewer", True, False),
        ("payroll_specialist", True, False),
        ("read_only", True, False),
    ],
)
def test_system_roles(role: str, view: bool, manage: bool) -> None:
    keys = _role(role)
    assert (SERVICES_VIEW.key in keys, SERVICES_MANAGE.key in keys) == (view, manage)


def test_feature_keys_are_seeded_in_the_practice_set() -> None:
    rows = {k.key: k for k in FeatureKey.objects.filter(key__startswith="practice.services.")}
    assert set(rows) == {"practice.services.read", "practice.services.write"}
    assert {k.product.code for k in rows.values()} == {"practice"}
    assert rows["practice.services.read"].is_read_only
    assert rows["practice.services.read"].description_i18n_key == (
        "catalogue.feature.practice.services.read"
    )


class _PracticeView(APIView):
    required_feature = {"GET": "practice.services.read", "POST": "accounting.contacts.write"}

    def get(self, request: object) -> None:  # pragma: no cover - never dispatched
        return None

    def post(self, request: object) -> None:  # pragma: no cover
        return None


def test_practice_keys_are_always_included_without_an_organisation() -> None:
    factory = APIRequestFactory()
    view = _PracticeView()
    assert RequiresFeature().has_permission(view.initialize_request(factory.get("/")), view)
    with pytest.raises(APIException) as gated:
        RequiresFeature().has_permission(view.initialize_request(factory.post("/")), view)
    assert gated.value.status_code == 402

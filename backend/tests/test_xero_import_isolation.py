"""T-01-T53 — feature key + permission + tenant isolation of the importer's endpoints: every
endpoint declares data.import and its feature key (CORE: in every package and the trial, never
gated — the plan's platform.migration); organisation B can't read or act on organisation A's
batch (404 for every batch route, under either organisation's URL); a member without
data.import is refused (403)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.urls import get_resolver

from numo9.catalogue.drf import CORE
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.xero_import import urls as importer_urls
from numo9.xero_import.models import ImportBatch
from tests.workspace_helpers import user
from tests.xero_import_helpers import OWNERS, import_org

pytestmark = pytest.mark.django_db

BATCH_ROUTES = (
    ("get", ""),
    ("get", "/dry-run"),
    ("post", "/dry-run"),
    ("get", "/dry-run/rows"),
    ("get", "/decisions"),
    ("post", "/decisions/build"),
    ("get", "/import"),
    ("post", "/import"),
    ("get", "/tieout"),
    ("post", "/tieout"),
    ("get", "/tieout/drill?code=1010&date=2026-06-30"),
    ("get", "/exceptions"),
    ("post", "/exceptions"),
    ("post", "/exceptions/fix"),
    ("post", "/undo"),
    ("get", "/finalise"),
    ("post", "/finalise"),
    ("get", "/audit"),
    ("get", "/audit/export?file_type=csv"),
    ("post", "/files"),
)


def test_every_endpoint_declares_data_import_and_the_core_feature() -> None:
    from numo9.rbac.drf import ATTRIBUTE
    from numo9.xero_import.permissions import DATA_IMPORT

    checked = 0
    for pattern in importer_urls.urlpatterns:
        view = pattern.callback.view_class  # type: ignore[attr-defined]
        assert getattr(view, "required_feature", None) == CORE, pattern.name
        if pattern.name == "practice-migrations-board":
            continue  # a practice route: membership + practice.directory.view, in the view
        for verb in ("get", "post", "put", "patch", "delete"):
            handler = getattr(view, verb, None)
            if handler is not None:
                assert getattr(handler, ATTRIBUTE, None) == DATA_IMPORT.key, (pattern.name, verb)
                checked += 1
    assert checked == 29  # every method of every organisation route
    assert get_resolver()  # the URLconf loads


def test_org_b_cannot_read_or_act_on_org_a_batch() -> None:
    org_a = import_org("Org A Ltd")
    org_b = import_org("Org B Ltd")
    with org_context(org_a):
        batch = ImportBatch.objects.create(organisation=org_a, conversion_date=dt.date(2026, 7, 1))
    client = Client()
    client.force_login(OWNERS[org_b.pk])
    for org in (org_b, org_a):  # org A's batch under B's URL, and under A's (B isn't a member)
        base = f"/api/v1/o/{org.public_id}/imports/xero/batches/{batch.public_id}"
        for verb, path in BATCH_ROUTES:
            answer = getattr(client, verb)(f"{base}{path}", content_type="application/json")
            assert answer.status_code == 404, (str(org), verb, path, answer.status_code)
    with org_context(org_a):
        assert ImportBatch.objects.get(pk=batch.pk).status == "draft"  # nothing happened


def test_member_without_data_import_is_refused() -> None:
    org = import_org("Permissions Ltd")
    clerk = user("clerk@permissions.ca")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="sales")
    client = Client()
    client.force_login(clerk)
    answer: Any = client.get(f"/api/v1/o/{org.public_id}/imports/xero/batches")
    assert answer.status_code == 403

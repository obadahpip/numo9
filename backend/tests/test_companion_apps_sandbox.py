"""W-02-T15 — demo-organisation sandbox mode.

Acceptance: an installation on a demo organisation is flagged ``sandbox``, its token reaches only
the demo's data, it never appears in platform metrics, and it is refused once the organisation is
no longer a demo."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.companion_apps.metrics import install_counts
from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
WRITER: dict[str, Any] = {
    "scopes": ["accounting:read", "accounting:write"],
    "feature_keys": ["app.bank.x.write"],
}


def test_demo_install_is_a_sandbox_left_out_of_metrics() -> None:
    registered(**WRITER)
    demo, owner = org_and_owner("Demo Co", "demo@numo9.ca")
    Organisation.objects.filter(pk=demo.pk).update(is_demo=True)
    demo.refresh_from_db()
    real, owner2 = org_and_owner("Real Co", "real@numo9.ca")
    sandbox = install_app(demo, owner)
    install_app(real, owner2)
    assert sandbox.sandbox is True
    assert install_counts() == {"bank": 1}

    token = app_token(sandbox)
    made = call(
        token,
        "post",
        "/api/public/v1/contacts",
        {"display_name": "Demo supplier", "roles": ["supplier"]},
    )
    assert made.status_code == 201, made.content
    with org_context(real):
        assert not Contact.objects.filter(display_name="Demo supplier").exists()
    with org_context(demo):
        assert Contact.objects.filter(display_name="Demo supplier").exists()

    Organisation.objects.filter(pk=demo.pk).update(is_demo=False)
    response = call(token, "get", "/api/public/v1/accounts")
    assert response.status_code == 403 and response.json()["code"] == "companion_apps.suspended"

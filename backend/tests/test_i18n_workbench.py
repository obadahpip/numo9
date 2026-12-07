"""Platform console › Translations — the translator workbench API (X-01-T23).

Acceptance (with a TMS): the Platform Owner edits a key; the change goes to the TMS (which commits
it and opens the next sync PR). Here the TMS is a recorded fake transport (no live Weblate).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.i18n import tms, workbench
from tests.test_platform_lists import staff
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db
LIST = "/api/v1/platform/translations"
KEY = "shell.language.label"


class FakeWeblate:
    """Records the calls; answers like Weblate's API."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []

    def __call__(self, method: str, url: str, **kwargs: Any) -> Any:
        self.calls.append((method, url, kwargs.get("json")))
        response = mock.Mock(status_code=200, text="")
        if method == "GET":
            response.json.return_value = {"results": [{"id": 4242}], "next": None}
        else:
            response.json.return_value = {"id": 4242, "state": kwargs["json"]["state"]}
        response.content = b"{}"
        return response


@pytest.fixture
def owner() -> Client:
    return staff("platform_owner")


@pytest.fixture
def weblate() -> Iterator[FakeWeblate]:
    fake = FakeWeblate()
    real = tms.client_from_settings

    def configured() -> tms.WeblateClient | None:
        client = real()
        if client is not None:
            client.transport = fake
        return client

    with (
        override_settings(NUMO9_TMS_URL="https://translate.test", NUMO9_TMS_TOKEN="t0k"),  # noqa: S106
        mock.patch.object(tms, "client_from_settings", configured),
    ):
        yield fake


def test_list_shows_source_french_status_and_counts(owner: Client) -> None:
    body = owner.get(LIST, {"surface": "frontend", "q": KEY}).json()
    assert set(body["counts"]) == {"missing", "needs_review", "translated", "approved"}
    row = next(r for r in body["results"] if r["key"] == KEY)
    assert (row["source"], row["target"], row["status"]) == ("Language", "Langue", "translated")
    missing = owner.get(LIST, {"surface": "frontend", "status": "missing"}).json()
    assert missing["count"] == body["counts"]["missing"]
    assert all(r["status"] == "missing" and r["target"] == "" for r in missing["results"])
    backend = owner.get(LIST, {"surface": "backend", "q": "Quebec contacts"}).json()
    assert backend["results"][0]["target"] == "Contacts du Québec en français par défaut"


def test_platform_owner_edits_a_key_through_the_tms(owner: Client, weblate: FakeWeblate) -> None:
    response = owner.patch(
        f"{LIST}/frontend/{KEY}",
        json.dumps({"fr": "Langue d’affichage", "status": "approved"}),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    assert response.json()["target"] == "Langue d’affichage"
    (find, patch) = weblate.calls
    assert find[0] == "GET" and "/translations/numo9/frontend/fr_CA/units/" in find[1]
    assert patch == (
        "PATCH",
        "https://translate.test/api/units/4242/",
        {
            "target": ["Langue d’affichage"],
            "state": tms.STATE_APPROVED,
        },
    )
    event = AuditEvent.objects.unscoped(reason="test").get(action="i18n.translation.updated")
    assert event.changes == {
        "fr": ["Langue", "Langue d’affichage"],
        "status": ["translated", "approved"],
    }


def test_without_a_tms_nothing_is_pretended(owner: Client) -> None:
    with override_settings(NUMO9_TMS_URL=""):
        response = owner.patch(
            f"{LIST}/frontend/{KEY}", json.dumps({"fr": "Langue"}), content_type="application/json"
        )
    assert response.status_code == 503
    assert response.json()["code"] == "i18n.tms.not_configured"


def test_french_is_checked_before_it_is_sent(owner: Client, weblate: FakeWeblate) -> None:
    def save(key: str, fr: str) -> Any:
        return owner.patch(
            f"{LIST}/frontend/{key}", json.dumps({"fr": fr}), content_type="application/json"
        )

    bad_icu = save("shell.language.label", "{count, plural, one {#}}")
    assert bad_icu.status_code == 400 and "ICU" in bad_icu.json()["detail"]
    forbidden = save(KEY, "Langue de l’e-mail")
    assert forbidden.status_code == 400 and "courriel" in forbidden.json()["detail"]
    assert save("no.such.key", "x").status_code == 404
    assert weblate.calls == []


def test_glossary_hints_and_screenshots(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    assert workbench.hints("Envoyer la TVA par e-mail") == [
        "« TVA » → TPS/TVH (fédérale) ou TVQ (Québec)",
        "« e-mail » → courriel (adresse courriel, par courriel)",
    ]
    index = tmp_path / "index.json"
    index.write_text(json.dumps({"keys": {KEY: "https://translate.test/screenshot/7/"}}), "utf-8")
    monkeypatch.setattr(workbench, "SCREENSHOTS_FILE", index)
    row = workbench.find("frontend", KEY)
    assert row is not None and row.screenshot == "https://translate.test/screenshot/7/"


def test_only_platform_staff_with_the_permissions() -> None:
    outsider = Client()
    outsider.force_login(user("dana@maple.ca"))
    assert outsider.get(LIST).status_code in (403, 404)
    support = staff("platform_support")
    response = support.patch(
        f"{LIST}/frontend/{KEY}", json.dumps({"fr": "x"}), content_type="application/json"
    )
    assert response.status_code in (403, 404)

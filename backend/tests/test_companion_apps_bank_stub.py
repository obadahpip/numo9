"""W-02-T26 — Numo9 Bank reference stub: a client-credentials job of the installation that sends
statement lines through ``BankStatementSource`` via the public API only.

Acceptance: the stub imports 10 lines through the API; duplicates 0 on rerun (the rerun imports
none — all ten are recognised as duplicates); the lines are marked ``numo9_bank``; the activity
shows the calls; a token without ``bank_statements:write`` is refused; the stub refuses to run
for an uninstalled installation."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.banking.models import StatementImport, StatementLine
from numo9.banking.services import create_bank_account
from numo9.companion_apps.bank_stub import BankFeed, StubError, run
from numo9.companion_apps.services import uninstall
from numo9.tenancy.context import org_context
from tests.companion_app_helpers import call, install_app, registered
from tests.public_api_helpers import issue_key, org_and_owner

pytestmark = pytest.mark.django_db


class InProcess:
    """The public API in this process (the Django test client) — still only public URLs."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def form(self, path: str, data: dict[str, str]) -> tuple[int, Any]:
        self.paths.append(path)
        response = Client().post(path, data)
        return response.status_code, response.json()

    def get(self, path: str, token: str) -> tuple[int, Any]:
        self.paths.append(path)
        response = Client().get(path, headers={"Authorization": f"Bearer {token}"})
        return response.status_code, response.json()

    def post(self, path: str, token: str, body: dict[str, Any]) -> tuple[int, Any]:
        self.paths.append(path)
        response = call(token, "post", path, body)
        return response.status_code, response.json()


def test_stub_imports_ten_lines_and_none_on_rerun() -> None:
    registered()
    org, owner = org_and_owner()
    with org_context(org):
        bank = create_bank_account(org, type="chequing", display_name="TD Business Chequing")
    installation = install_app(org, owner)
    transport = InProcess()

    first = run(installation, transport)
    assert (first["total"], first["new"], first["duplicate"]) == (10, 10, 0)
    assert first["source"] == "numo9_bank"
    assert all(p.startswith(("/oauth/", "/api/public/v1/")) for p in transport.paths)

    again = run(installation, transport)
    assert (again["total"], again["new"], again["duplicate"]) == (10, 0, 10)
    with org_context(org):
        assert StatementLine.objects.filter(bank_account=bank).count() == 10
        assert set(StatementImport.objects.values_list("source_name", flat=True)) == {"numo9_bank"}

    browser = Client()
    browser.force_login(owner)
    url = f"/api/v1/o/{org.public_id}/apps/installations/{installation.public_id}/activity"
    paths = {row["path"] for row in browser.get(url).json()["calls"]}
    assert f"/api/public/v1/bank-accounts/{bank.public_id}/statement-lines" in paths

    uninstall(org, "bank", user=owner)
    installation.refresh_from_db()
    with pytest.raises(StubError):
        run(installation, transport)
    with org_context(org):
        assert StatementLine.objects.filter(bank_account=bank).count() == 10  # data stays


def test_statement_lines_need_the_scope_and_other_integrations_are_api() -> None:
    org, _owner = org_and_owner()
    with org_context(org):
        bank = create_bank_account(org, type="chequing", display_name="Chequing")
    path = f"/api/public/v1/bank-accounts/{bank.public_id}/statement-lines"
    lines = {"lines": BankFeed().lines(str(bank.public_id))[:2]}
    _key, reader = issue_key(org, ["accounting:read"])
    assert call(reader, "post", path, lines).status_code == 403
    _key, writer = issue_key(org, ["accounting:read", "bank_statements:write"], name="ERP")
    made = call(writer, "post", path, lines)
    assert made.status_code == 201, made.content
    assert made.json()["source"] == "api" and made.json()["new"] == 2
    listing = call(writer, "get", "/api/public/v1/bank-accounts").json()["data"]
    assert listing[0]["name"] == "Chequing" and "transit" not in str(listing[0])
    bad = call(writer, "post", path, {"lines": [{"date": "x", "amount": "1"}]})
    assert bad.status_code == 400

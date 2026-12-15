"""Numo9 Bank — reference stub (W-02-T26): what Numo9's own banking app does, end to end, through
the **public API only** (no import of the banking app's internals — gap-50: Numo9's own apps prove
the public API):

1. a client-credentials access token of the organisation's installation (``POST /oauth/token/``
   with the installation's client id and secret);
2. its bank accounts (``GET /api/public/v1/bank-accounts``) — the one asked for, else the first;
3. the statement lines of the stub's bank feed (``BankFeed``: ten deterministic lines per account
   with stable bank transaction ids) sent to ``POST /api/public/v1/bank-accounts/<id>/statement-
   lines`` — the server reads them through ``BankStatementSource`` (``numo9_bank``) with F-02's
   duplicate rule, so a rerun imports **0** lines.

``run(installation, transport)`` returns the server's counts. ``HttpTransport(base_url)`` talks to
a running Numo9 (``manage.py run_bank_stub``); tests use an in-process transport. The stub is a
development and demo tool: the command refuses to run unless ``NUMO9_BANK_STUB_ENABLED`` is on
(Phase 8 §8 "stub behind a flag").
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from .models import AppInstallation, InstallStatus

TOKEN_PATH = "/oauth/token/"  # noqa: S105 — a URL path, not a secret
ACCOUNTS_PATH = "/api/public/v1/bank-accounts"
LINES_PATH = "/api/public/v1/bank-accounts/{id}/statement-lines"


class StubError(RuntimeError):
    pass


class Transport(Protocol):
    def form(self, path: str, data: dict[str, str]) -> tuple[int, Any]: ...

    def get(self, path: str, token: str) -> tuple[int, Any]: ...

    def post(self, path: str, token: str, body: dict[str, Any]) -> tuple[int, Any]: ...


@dataclass
class HttpTransport:
    base_url: str
    timeout: float = 30.0

    def _url(self, path: str) -> str:
        return self.base_url.rstrip("/") + path

    def form(self, path: str, data: dict[str, str]) -> tuple[int, Any]:
        import requests

        response = requests.post(self._url(path), data=data, timeout=self.timeout)
        return response.status_code, response.json()

    def get(self, path: str, token: str) -> tuple[int, Any]:
        import requests

        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(self._url(path), headers=headers, timeout=self.timeout)
        return response.status_code, response.json()

    def post(self, path: str, token: str, body: dict[str, Any]) -> tuple[int, Any]:
        import requests

        headers = {"Authorization": f"Bearer {token}"}
        response = requests.post(self._url(path), json=body, headers=headers, timeout=self.timeout)
        return response.status_code, response.json()


class BankFeed:
    """The stub's "bank": ten lines per account, the same every time (stable transaction ids)."""

    LINES = (
        ("Deposit — Spruce Shop sales", "1250.00"),
        ("Hydro-Québec", "-142.37"),
        ("Bell Canada", "-89.99"),
        ("Interac e-Transfer from Birch Books", "480.00"),
        ("Staples Business Depot", "-63.15"),
        ("Bank fee", "-14.95"),
        ("Deposit — Spruce Shop sales", "980.40"),
        ("Rent — 120 King St W", "-1800.00"),
        ("Interest", "0.42"),
        ("Esso", "-71.20"),
    )

    def __init__(self, start: dt.date | None = None) -> None:
        self.start = start or dt.date(2026, 12, 1)

    def lines(self, account_id: str) -> list[dict[str, Any]]:
        out = []
        for n, (description, amount) in enumerate(self.LINES, start=1):
            out.append(
                {
                    "date": (self.start + dt.timedelta(days=n - 1)).isoformat(),
                    "amount": str(Decimal(amount)),
                    "description": description,
                    "fitid": f"N9B-{account_id[:8]}-{n:04d}",
                }
            )
        return out


def run(
    installation: AppInstallation,
    transport: Transport,
    *,
    account_id: str | None = None,
    feed: BankFeed | None = None,
) -> dict[str, Any]:
    if installation.status == InstallStatus.UNINSTALLED or installation.oauth_application is None:
        raise StubError("The installation is uninstalled.")
    status, body = transport.form(
        TOKEN_PATH,
        {
            "grant_type": "client_credentials",
            "client_id": installation.oauth_application.client_id,
            "client_secret": installation.client_secret,
        },
    )
    if status != 200:
        raise StubError(f"No token ({status}): {body}")
    token = str(body["access_token"])
    status, page = transport.get(ACCOUNTS_PATH, token)
    if status != 200:
        raise StubError(f"Bank accounts refused ({status}): {page}")
    accounts = [row["id"] for row in page.get("data", [])]
    if account_id is not None:
        accounts = [a for a in accounts if a == account_id]
    if not accounts:
        raise StubError("No bank account to import into.")
    target = accounts[0]
    lines = (feed or BankFeed()).lines(target)
    status, result = transport.post(LINES_PATH.format(id=target), token, {"lines": lines})
    if status != 201:
        raise StubError(f"Statement lines refused ({status}): {result}")
    return dict(result)

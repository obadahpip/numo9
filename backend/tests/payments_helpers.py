"""Shared helpers for the online-payments tests (P-01…): Stripe-shaped fixtures and a fake
Connect gateway (``NUMO9_CONNECT_GATEWAY``)."""

from __future__ import annotations

import copy
import hashlib
import hmac
import itertools
import json
import time
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "stripe_connect"
FAKE_PATH = "tests.payments_helpers.FakeConnectGateway"
_ids = itertools.count(1)


def fixture(name: str) -> dict[str, Any]:
    """A recorded Stripe object (``fixtures/stripe_connect/<name>.json``)."""
    data: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return data


def connect_event(
    event_type: str,
    obj: dict[str, Any],
    *,
    account: str = "acct_1QmapleTEST0001",
    created: int | None = None,
    event_id: str = "",
) -> dict[str, Any]:
    """A Connect event as Stripe sends it to the Connect endpoint (``account`` = the connected
    account the event happened on)."""
    return {
        "id": event_id or f"evt_conn_{next(_ids):06d}",
        "object": "event",
        "account": account,
        "api_version": "2025-06-30.basil",
        "type": event_type,
        "created": created if created is not None else int(time.time()),
        "livemode": False,
        "data": {"object": obj},
    }


def sign(payload: bytes, secret: str, timestamp: int | None = None) -> str:
    """A real ``Stripe-Signature`` header (HMAC-SHA256 of ``t.payload`` with the secret)."""
    stamp = int(time.time()) if timestamp is None else timestamp
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={digest}"


class FakeConnectGateway:
    """A recording stand-in for Stripe Connect; state is per test (``reset()``)."""

    calls: list[tuple[str, dict[str, Any]]] = []
    accounts: dict[str, dict[str, Any]] = {}
    by_key: dict[str, str] = {}
    unreachable: bool = False
    balance_transactions: dict[str, list[dict[str, Any]]] = {}
    balances: dict[str, dict[str, Any]] = {}

    @classmethod
    def reset(cls) -> None:
        cls.calls, cls.accounts, cls.by_key = [], {}, {}
        cls.unreachable = False
        cls.balance_transactions, cls.balances = {}, {}

    @classmethod
    def set_account(cls, name: str, account: str = "acct_1QmapleTEST0001") -> dict[str, Any]:
        data = fixture(name)
        data["id"] = account
        cls.accounts[account] = data
        return data

    def _call(self, call: str, **params: Any) -> None:
        from numo9.payments.errors import GatewayError

        type(self).calls.append((call, params))
        if type(self).unreachable:
            raise GatewayError("Could not connect to Stripe", reachable=False)

    def create_account(self, **params: Any) -> dict[str, Any]:
        self._call("create_account", **params)
        cls = type(self)
        key = params["idempotency_key"]
        if key not in cls.by_key:
            account = f"acct_1Qfake{len(cls.by_key) + 1:010d}"
            data = fixture("account_new")
            data["id"] = account
            data["email"] = params.get("email", "")
            data["metadata"] = params.get("metadata", {})
            cls.accounts[account] = data
            cls.by_key[key] = account
        return copy.deepcopy(cls.accounts[cls.by_key[key]])

    def retrieve_account(self, account: str) -> dict[str, Any]:
        self._call("retrieve_account", account=account)
        return copy.deepcopy(type(self).accounts[account])

    def create_account_session(self, account: str) -> str:
        self._call("create_account_session", account=account)
        return f"accs_secret_{account}"

    def create_account_link(self, account: str, *, refresh_url: str, return_url: str) -> str:
        self._call(
            "create_account_link", account=account, refresh_url=refresh_url, return_url=return_url
        )
        return f"https://connect.stripe.com/setup/e/{account}/link"

    def create_login_link(self, account: str) -> str:
        self._call("create_login_link", account=account)
        return f"https://connect.stripe.com/express/{account}/login"

    def oauth_token(self, code: str) -> str:
        self._call("oauth_token", code=code)
        account = "acct_1Qstandard00001"
        type(self).accounts.setdefault(account, fixture("account_active") | {"id": account})
        return account


def owned_org(name: str = "Maple & Pine Supply Co.") -> tuple[Any, Any]:
    """An Ontario organisation with the template chart and an owner: (organisation, owner)."""
    from numo9.accounts.models import User
    from numo9.ledger.template import load_template
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation, OrganisationMember

    org = Organisation.objects.create(name=name)
    owner = User.objects.create_user(
        f"owner{next(_ids)}@maple.ca", password="x" * 12, name="Olivia Tremblay"
    )
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    with org_context(org):
        load_template(org, "ON")
    return org, owner

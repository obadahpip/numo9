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


def fixture(name: str) -> Any:
    """A recorded Stripe object or list (``fixtures/stripe_connect/<name>.json``)."""
    data: Any = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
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
    #: P-04: an off-session charge is declined with this message (e.g. "Your card was declined.").
    decline: str = ""
    balance_transactions: dict[str, list[dict[str, Any]]] = {}
    balances: dict[str, dict[str, Any]] = {}
    recent_transactions: list[dict[str, Any]] = []

    @classmethod
    def reset(cls) -> None:
        cls.calls, cls.accounts, cls.by_key = [], {}, {}
        cls.unreachable = False
        cls.decline = ""
        cls.balance_transactions, cls.balances, cls.recent_transactions = {}, {}, []
        cls.intents = {}
        cls.transactions = {}
        cls.sessions = {}
        cls.refunds = {}
        cls.refund_status = "succeeded"
        cls.disputes = {}
        cls.files = []
        cls.customers = {}
        cls.setup_intents = {}
        cls.payment_methods = {}

    @classmethod
    def set_account(cls, name: str, account: str = "acct_1QmapleTEST0001") -> dict[str, Any]:
        data: dict[str, Any] = fixture(name)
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

    def payout_balance_transactions(self, account: str, payout: str) -> list[dict[str, Any]]:
        self._call("payout_balance_transactions", account=account, payout=payout)
        return copy.deepcopy(type(self).balance_transactions.get(payout, []))

    def retrieve_balance(self, account: str) -> dict[str, Any]:
        self._call("retrieve_balance", account=account)
        return copy.deepcopy(type(self).balances.get(account, {"available": [], "pending": []}))

    def balance_transactions_since(self, account: str, created_after: int) -> list[dict[str, Any]]:
        self._call("balance_transactions_since", account=account, created_after=created_after)
        return [
            copy.deepcopy(t)
            for t in type(self).recent_transactions
            if int(t.get("created") or 0) > created_after
        ]

    intents: dict[str, dict[str, Any]] = {}

    def create_payment_intent(self, account: str, **params: Any) -> dict[str, Any]:
        self._call("create_payment_intent", account=account, **params)
        cls = type(self)
        key = params["idempotency_key"]
        if key not in cls.by_key:
            intent = f"pi_fake{len(cls.intents) + 1:06d}"
            cls.intents[intent] = {
                "id": intent,
                "object": "payment_intent",
                "amount": params["amount"],
                "currency": params["currency"].lower(),
                "status": "requires_payment_method",
                "client_secret": f"{intent}_secret_x",
                "metadata": params["metadata"],
                "payment_method_types": params["methods"],
            }
            if params.get("off_session"):
                # P-04-T07: confirmed at once — a debit is pending, a card succeeds or is declined
                if cls.decline:
                    from numo9.payments.errors import GatewayError

                    del cls.intents[intent]
                    raise GatewayError(cls.decline)
                pad = params["methods"] == ["acss_debit"]
                cls.intents[intent]["status"] = "processing" if pad else "succeeded"
                cls.intents[intent]["customer"] = params.get("customer")
                cls.intents[intent]["payment_method"] = params.get("payment_method")
            cls.by_key[key] = intent
        return copy.deepcopy(cls.intents[cls.by_key[key]])

    def retrieve_payment_intent(self, account: str, intent: str) -> dict[str, Any]:
        self._call("retrieve_payment_intent", account=account, intent=intent)
        return copy.deepcopy(type(self).intents[intent])

    transactions: dict[str, dict[str, Any]] = {}

    def retrieve_balance_transaction(self, account: str, transaction: str) -> dict[str, Any]:
        self._call("retrieve_balance_transaction", account=account, transaction=transaction)
        return copy.deepcopy(type(self).transactions[transaction])

    def cancel_payment_intent(self, account: str, intent: str) -> dict[str, Any]:
        self._call("cancel_payment_intent", account=account, intent=intent)
        type(self).intents[intent]["status"] = "canceled"
        return copy.deepcopy(type(self).intents[intent])

    sessions: dict[str, dict[str, Any]] = {}
    refunds: dict[str, dict[str, Any]] = {}
    disputes: dict[str, dict[str, Any]] = {}
    files: list[dict[str, Any]] = []

    def create_checkout_session(self, account: str, **params: Any) -> dict[str, Any]:
        self._call("create_checkout_session", account=account, **params)
        cls = type(self)
        key = params["idempotency_key"]
        if key not in cls.by_key:
            session = f"cs_test_fake{len(cls.sessions) + 1:06d}"
            intent = f"pi_fakecs{len(cls.sessions) + 1:06d}"
            amount = sum(
                int(item["price_data"]["unit_amount"]) * int(item["quantity"])
                for item in params["line_items"]
            )
            cls.sessions[session] = {
                "id": session,
                "object": "checkout.session",
                "mode": "payment",
                "status": "open",
                "payment_status": "unpaid",
                "amount_total": amount,
                "currency": params["currency"].lower(),
                "url": f"https://checkout.stripe.com/c/pay/{session}",
                "expires_at": params.get("expires_at") or int(time.time()) + 86400,
                "metadata": params["metadata"],
                "client_reference_id": params.get("client_reference_id", ""),
                "payment_intent": intent,
                "payment_method_types": params["methods"],
                "line_items": params["line_items"],
            }
            cls.by_key[key] = session
        return copy.deepcopy(cls.sessions[cls.by_key[key]])

    def retrieve_checkout_session(self, account: str, session: str) -> dict[str, Any]:
        self._call("retrieve_checkout_session", account=account, session=session)
        return copy.deepcopy(type(self).sessions[session])

    def create_refund(self, account: str, **params: Any) -> dict[str, Any]:
        self._call("create_refund", account=account, **params)
        cls = type(self)
        key = params["idempotency_key"]
        if key not in cls.by_key:
            refund = f"re_fake{len(cls.refunds) + 1:06d}"
            cls.refunds[refund] = {
                "id": refund,
                "object": "refund",
                "amount": params["amount"],
                "payment_intent": params["payment_intent"],
                "status": cls.refund_status,
                "reason": params.get("reason") or None,
                "metadata": params["metadata"],
            }
            cls.by_key[key] = refund
        return copy.deepcopy(cls.refunds[cls.by_key[key]])

    refund_status: str = "succeeded"

    def upload_file(self, account: str, **params: Any) -> dict[str, Any]:
        self._call(
            "upload_file", account=account, filename=params["filename"], size=len(params["content"])
        )
        cls = type(self)
        made = {
            "id": f"file_fake{len(cls.files) + 1:06d}",
            "object": "file",
            "filename": params["filename"],
        }
        cls.files.append({**made, "content": params["content"], "account": account})
        return made

    def update_dispute(self, account: str, dispute: str, **params: Any) -> dict[str, Any]:
        self._call("update_dispute", account=account, dispute=dispute, **params)
        cls = type(self)
        cls.disputes[dispute] = {
            "id": dispute,
            "object": "dispute",
            "evidence": params["evidence"],
            "status": "under_review" if params["submit"] else "needs_response",
        }
        return copy.deepcopy(cls.disputes[dispute])

    customers: dict[str, dict[str, Any]] = {}

    def create_customer(self, account: str, **params: Any) -> dict[str, Any]:
        """P-04-T03: the same idempotency key answers the same customer (as Stripe does)."""
        self._call("create_customer", account=account, **params)
        cls = type(self)
        key = params["idempotency_key"]
        if key not in cls.by_key:
            customer = f"cus_fake{len(cls.customers) + 1:06d}"
            cls.customers[customer] = {
                "id": customer,
                "object": "customer",
                "name": params["name"],
                "email": params.get("email") or None,
                "metadata": params["metadata"],
            }
            cls.by_key[key] = customer
        return copy.deepcopy(cls.customers[cls.by_key[key]])

    setup_intents: dict[str, dict[str, Any]] = {}
    payment_methods: dict[str, dict[str, Any]] = {}

    def create_setup_intent(self, account: str, **params: Any) -> dict[str, Any]:
        self._call("create_setup_intent", account=account, **params)
        cls = type(self)
        key = params["idempotency_key"]
        if key not in cls.by_key:
            seti = f"seti_fake{len(cls.setup_intents) + 1:06d}"
            cls.setup_intents[seti] = {
                "id": seti,
                "object": "setup_intent",
                "customer": params["customer"],
                "status": "requires_payment_method",
                "client_secret": f"{seti}_secret_s",
                "payment_method_types": params["methods"],
                "metadata": params["metadata"],
                "payment_method": None,
                "mandate": None,
                "next_action": None,
                "last_setup_error": None,
            }
            cls.by_key[key] = seti
        return copy.deepcopy(cls.setup_intents[cls.by_key[key]])

    def retrieve_setup_intent(self, account: str, setup_intent: str) -> dict[str, Any]:
        self._call("retrieve_setup_intent", account=account, setup_intent=setup_intent)
        return copy.deepcopy(type(self).setup_intents[setup_intent])

    def retrieve_payment_method(self, account: str, payment_method: str) -> dict[str, Any]:
        self._call("retrieve_payment_method", account=account, payment_method=payment_method)
        return copy.deepcopy(type(self).payment_methods[payment_method])

    def detach_payment_method(self, account: str, payment_method: str) -> dict[str, Any]:
        self._call("detach_payment_method", account=account, payment_method=payment_method)
        detached = copy.deepcopy(type(self).payment_methods[payment_method])
        detached["customer"] = None
        return detached

    @classmethod
    def complete_setup(
        cls, setup_intent: str, *, microdeposits: bool = False, card: bool = False
    ) -> dict[str, Any]:
        """What Stripe does when the payer authorizes in test mode (Stripe.js confirm): the
        payment method (with the details Stripe really returns — institution / transit numbers for
        PAD, which Numo9 must never keep) and, for PAD, a mandate; micro-deposits → requires
        action."""
        intent = cls.setup_intents[setup_intent]
        pm = f"pm_fake{len(cls.payment_methods) + 1:06d}"
        if card:
            cls.payment_methods[pm] = {
                "id": pm,
                "object": "payment_method",
                "type": "card",
                "card": {
                    "brand": "visa",
                    "last4": "4242",
                    "exp_month": 12,
                    "exp_year": 2030,
                    "fingerprint": "Xt5EWLLDS7FJjR1c",
                },
            }
        else:
            cls.payment_methods[pm] = {
                "id": pm,
                "object": "payment_method",
                "type": "acss_debit",
                "acss_debit": {
                    "bank_name": "TD CANADA TRUST",
                    "institution_number": "004",
                    "transit_number": "12345",
                    "last4": "6789",
                    "fingerprint": "Gf1Jx9pE0kQ2bz7A",
                },
            }
        intent["payment_method"] = pm
        if microdeposits:
            intent["status"] = "requires_action"
            intent["next_action"] = {"type": "verify_with_microdeposits"}
        else:
            intent["status"] = "succeeded"
            intent["next_action"] = None
            intent["mandate"] = None if card else f"mandate_fake{len(cls.payment_methods):06d}"
        return copy.deepcopy(intent)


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


def connected_books(status: str = "account_active") -> dict[str, Any]:
    """An Ontario organisation with an operating chequing account, connected to Stripe (the fake
    gateway must be active) with its clearing / fee / payout mapping and the account in
    ``status`` (a fixture name)."""
    from numo9.banking.services import create_bank_account
    from numo9.payments.onboarding import apply_account, connect

    org, owner = owned_org()
    bank = create_bank_account(org, type="chequing", display_name="Operating chequing", user=owner)
    gateway = connect(org, owner)
    data = FakeConnectGateway.set_account(status, gateway.stripe_account_id)
    apply_account(gateway, data)
    return {"org": org, "owner": owner, "bank": bank, "gateway": gateway}


def charge_into_clearing(books: dict[str, Any], amount: str, day: Any = None) -> Any:
    """A payment sitting in Stripe Clearing (what P-02 posts: Dr Stripe Clearing / Cr …) — here
    against sales so the P-01 tests don't depend on invoices."""
    import datetime as dt
    from decimal import Decimal

    from numo9.ledger.models import Account, JournalType
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.tenancy.context import org_context

    org, gateway = books["org"], books["gateway"]
    with org_context(org):
        sales = Account.objects.filter(type="revenue", system_role="").order_by("code").first()
        assert sales is not None
        return post_journal(
            JournalSpec(
                date=day or dt.date(2026, 12, 1),
                type=JournalType.MANUAL,
                narration="Card payment",
                lines=[
                    LineSpec(gateway.clearing_account.gl_account, debit=Decimal(amount)),
                    LineSpec(sales, credit=Decimal(amount)),
                ],
            ),
            organisation=org,
            user=books["owner"],
        )


def gl_balance(org: Any, account: Any) -> Any:
    """Debit − credit of a ledger account over every posted line (reversed entries and their
    reversals included: they net to zero)."""
    from django.db.models import Sum

    from numo9.ledger.models import JournalLine
    from numo9.tenancy.context import org_context

    with org_context(org):
        sums = JournalLine.objects.filter(
            account=account, entry__status__in=("posted", "reversed")
        ).aggregate(debit=Sum("debit"), credit=Sum("credit"))
    return (sums["debit"] or 0) - (sums["credit"] or 0)

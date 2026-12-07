"""The Stripe Connect calls online payments make, behind one interface (P-01-T04, ADR-0020).

``OrgPaymentGateway`` is what the rest of Numo9 uses — never the ``stripe`` package directly.
``get_gateway()`` returns ``settings.NUMO9_CONNECT_GATEWAY`` (a dotted class path — the tests'
fake), else ``StripeConnectGateway`` when a Stripe secret key is configured for this environment
(``numo9.payments.config.secret_key``; ``STRIPE_API_BASE`` points the SDK at stripe-mock in CI),
else raises ``PaymentsUnavailable`` (503 ``payments.unavailable``).

Every call that acts on a connected account sends the ``Stripe-Account`` header (direct charges:
the organisation is the merchant of record); every call that creates something carries an
idempotency key derived from Numo9 ids, so a retried request never creates a second account.
Stripe errors become ``GatewayError`` — ``reachable=False`` when Stripe did not answer (connection
or timeout), so callers can tell "Stripe is down" from "Stripe said no".
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, TypeVar

from django.conf import settings
from django.utils.module_loading import import_string

from .errors import GatewayError, PaymentsUnavailable

T = TypeVar("T")

#: Capabilities requested for an Express account: cards (and wallets on them), transfers (Stripe
#: requires it with card payments on Connect) and Canadian pre-authorized debit (P-04).
EXPRESS_CAPABILITIES: dict[str, dict[str, bool]] = {
    "card_payments": {"requested": True},
    "transfers": {"requested": True},
    "acss_debit_payments": {"requested": True},
}


class SignatureInvalid(ValueError):
    """The webhook's ``Stripe-Signature`` doesn't match the payload (or is too old)."""


#: Stripe's default tolerance: a signed request older than 5 minutes is refused (replay window).
SIGNATURE_TOLERANCE = 300


def verify_signature(payload: bytes, signature: str, secret: str) -> dict[str, Any]:
    """Verify a ``Stripe-Signature`` header (HMAC-SHA256 of ``t.payload`` with the endpoint
    secret, timestamp within ``SIGNATURE_TOLERANCE``) and return the event as a dict; raise
    ``SignatureInvalid``. Needs no API key — it works with any gateway, the tests' fake included."""
    import json

    import stripe

    try:
        stripe.WebhookSignature.verify_header(
            payload.decode("utf-8"), signature, secret, SIGNATURE_TOLERANCE
        )
        event = json.loads(payload)
    except (stripe.SignatureVerificationError, ValueError, UnicodeDecodeError) as error:
        raise SignatureInvalid(str(error)) from error
    if not isinstance(event, dict):
        raise SignatureInvalid("not an event")
    return event


class OrgPaymentGateway(Protocol):
    def create_account(
        self,
        *,
        email: str,
        business_name: str,
        country: str,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Create an Express connected account; return the Stripe account object."""
        ...

    def retrieve_account(self, account: str) -> dict[str, Any]:
        """The connected account as Stripe has it now (status, requirements, capabilities)."""
        ...

    def create_account_session(self, account: str) -> str:
        """An Account Session for the embedded onboarding component; return its client secret."""
        ...

    def create_account_link(self, account: str, *, refresh_url: str, return_url: str) -> str:
        """A hosted onboarding link (fallback when the embedded component can't load)."""
        ...

    def create_login_link(self, account: str) -> str:
        """A one-time login link to the Express dashboard."""
        ...

    def oauth_token(self, code: str) -> str:
        """Standard accounts (OAuth): exchange the authorisation code; return ``acct_…``."""
        ...

    def payout_balance_transactions(self, account: str, payout: str) -> list[dict[str, Any]]:
        """The balance transactions a payout paid out (every page), on the connected account."""
        ...

    def retrieve_balance(self, account: str) -> dict[str, Any]:
        """The connected account's Stripe balance (available and pending, per currency)."""
        ...

    def balance_transactions_since(self, account: str, created_after: int) -> list[dict[str, Any]]:
        """The connected account's balance transactions created after a Unix time."""
        ...

    def create_payment_intent(
        self,
        account: str,
        *,
        amount: int,
        currency: str,
        methods: list[str],
        metadata: dict[str, str],
        idempotency_key: str,
        description: str = "",
        application_fee: int = 0,
        customer: str = "",
        payment_method: str = "",
        mandate: str = "",
        off_session: bool = False,
    ) -> dict[str, Any]:
        """A PaymentIntent on the connected account (direct charge); amount in cents. With
        ``off_session`` (P-04-T07) it charges the customer's saved payment method (and PAD
        mandate) at once: confirmed, no payer present."""
        ...

    def retrieve_payment_intent(self, account: str, intent: str) -> dict[str, Any]: ...

    def retrieve_balance_transaction(self, account: str, transaction: str) -> dict[str, Any]:
        """One balance transaction (amount and fee in the settlement currency, exchange rate)."""
        ...

    def cancel_payment_intent(self, account: str, intent: str) -> dict[str, Any]: ...

    def create_checkout_session(
        self,
        account: str,
        *,
        line_items: list[dict[str, Any]],
        currency: str,
        methods: list[str],
        metadata: dict[str, str],
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
        customer_email: str = "",
        client_reference_id: str = "",
        expires_at: int | None = None,
        application_fee: int = 0,
    ) -> dict[str, Any]:
        """A Stripe Checkout session (mode ``payment``) on the connected account (P-03-T03);
        amounts in cents; returns the session (``id`` ``cs_…``, ``url``, ``expires_at``)."""
        ...

    def retrieve_checkout_session(self, account: str, session: str) -> dict[str, Any]:
        """The session with its payment intent and latest charge expanded."""
        ...

    def upload_file(
        self, account: str, *, filename: str, content: bytes, purpose: str = "dispute_evidence"
    ) -> dict[str, Any]:
        """A file uploaded to the connected account (dispute evidence, P-05-T06); ``file_…``."""
        ...

    def update_dispute(
        self, account: str, dispute: str, *, evidence: dict[str, Any], submit: bool
    ) -> dict[str, Any]:
        """Set a dispute's evidence on the connected account and, with ``submit``, send it."""
        ...

    def create_refund(
        self,
        account: str,
        *,
        payment_intent: str,
        amount: int,
        reason: str,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """A refund of the payment intent on the connected account (P-05-T03); amount in cents;
        ``reason``: Stripe's ``requested_by_customer`` / ``duplicate`` / ``fraudulent``, or ""."""
        ...

    def create_customer(
        self,
        account: str,
        *,
        name: str,
        email: str,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """A Customer on the connected account (P-04-T03: one per contact)."""
        ...

    def create_setup_intent(
        self,
        account: str,
        *,
        customer: str,
        methods: list[str],
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        """A SetupIntent for off-session use (P-04-T04): PAD mandate or card saved for later."""
        ...

    def retrieve_setup_intent(self, account: str, setup_intent: str) -> dict[str, Any]: ...

    def retrieve_payment_method(self, account: str, payment_method: str) -> dict[str, Any]:
        """The payment method (what the screens show: bank name / brand and last 4)."""
        ...

    def detach_payment_method(self, account: str, payment_method: str) -> dict[str, Any]:
        """Remove a saved payment method from its customer (P-04-T10 "Remove")."""
        ...


def _plain(obj: Any) -> dict[str, Any]:
    to_dict = getattr(obj, "to_dict_recursive", None) or getattr(obj, "to_dict", None)
    return dict(to_dict()) if callable(to_dict) else dict(obj)


class StripeConnectGateway:
    """The Stripe API through the official client (``stripe`` package), with the platform key of
    this environment (``config.secret_key``)."""

    def __init__(self, secret_key: str | None = None) -> None:
        import stripe

        from .config import secret_key as configured_key

        options: dict[str, Any] = {
            # retried requests carry the same idempotency key (safe); 0 in tests
            "max_network_retries": int(getattr(settings, "NUMO9_STRIPE_NETWORK_RETRIES", 2)),
        }
        if getattr(settings, "STRIPE_API_BASE", ""):
            options["base_addresses"] = {
                "api": settings.STRIPE_API_BASE,
                "connect": settings.STRIPE_API_BASE,
            }
        self.stripe = stripe
        self.client = stripe.StripeClient(secret_key or configured_key(), **options)

    def _call(self, request: Callable[[], T]) -> T:
        stripe = self.stripe
        try:
            return request()
        except (stripe.APIConnectionError, stripe.RateLimitError) as error:
            raise GatewayError(str(error.user_message or error), reachable=False) from error
        except stripe.StripeError as error:
            if (error.http_status or 0) >= 500:
                raise GatewayError(str(error.user_message or error), reachable=False) from error
            raise GatewayError(str(error.user_message or error)) from error

    def create_account(
        self,
        *,
        email: str,
        business_name: str,
        country: str,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "type": "express",
            "country": country,
            "capabilities": EXPRESS_CAPABILITIES,
            "business_profile": {"name": business_name},
            "metadata": metadata,
        }
        if email:
            params["email"] = email
        return _plain(
            self._call(
                lambda: self.client.v1.accounts.create(
                    params=params,  # type: ignore[arg-type]
                    options={"idempotency_key": idempotency_key},
                )
            )
        )

    def retrieve_account(self, account: str) -> dict[str, Any]:
        return _plain(self._call(lambda: self.client.v1.accounts.retrieve(account)))

    def whoami(self) -> dict[str, Any]:
        """The account the key itself belongs to (a Standard account's own key, P-01-T05)."""
        return _plain(self._call(lambda: self.client.v1.accounts.retrieve_current()))

    def create_account_session(self, account: str) -> str:
        session = self._call(
            lambda: self.client.v1.account_sessions.create(
                params={
                    "account": account,
                    "components": {"account_onboarding": {"enabled": True}},
                }
            )
        )
        return str(session.client_secret)

    def create_account_link(self, account: str, *, refresh_url: str, return_url: str) -> str:
        link = self._call(
            lambda: self.client.v1.account_links.create(
                params={
                    "account": account,
                    "refresh_url": refresh_url,
                    "return_url": return_url,
                    "type": "account_onboarding",
                }
            )
        )
        return str(link.url)

    def create_login_link(self, account: str) -> str:
        link = self._call(lambda: self.client.v1.accounts.login_links.create(account))
        return str(link.url)

    def oauth_token(self, code: str) -> str:
        token = self._call(
            lambda: self.client.oauth.token(
                params={"grant_type": "authorization_code", "code": code}
            )
        )
        return str(token.stripe_user_id)

    def payout_balance_transactions(self, account: str, payout: str) -> list[dict[str, Any]]:
        page = self._call(
            lambda: self.client.v1.balance_transactions.list(
                params={"payout": payout, "limit": 100},
                options={"stripe_account": account},
            )
        )
        return [_plain(item) for item in self._call(lambda: list(page.auto_paging_iter()))]

    def retrieve_balance(self, account: str) -> dict[str, Any]:
        return _plain(
            self._call(lambda: self.client.v1.balance.retrieve(options={"stripe_account": account}))
        )

    def balance_transactions_since(self, account: str, created_after: int) -> list[dict[str, Any]]:
        page = self._call(
            lambda: self.client.v1.balance_transactions.list(
                params={"created": {"gt": created_after}, "limit": 100},
                options={"stripe_account": account},
            )
        )
        return [_plain(item) for item in self._call(lambda: list(page.auto_paging_iter()))]

    def create_payment_intent(
        self,
        account: str,
        *,
        amount: int,
        currency: str,
        methods: list[str],
        metadata: dict[str, str],
        idempotency_key: str,
        description: str = "",
        application_fee: int = 0,
        customer: str = "",
        payment_method: str = "",
        mandate: str = "",
        off_session: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "amount": amount,
            "currency": currency.lower(),
            "payment_method_types": methods,
            "metadata": metadata,
        }
        if description:
            params["description"] = description
        if application_fee > 0:
            params["application_fee_amount"] = application_fee
        if "acss_debit" in methods and not off_session:
            params["payment_method_options"] = {
                "acss_debit": {
                    "mandate_options": {
                        "payment_schedule": "sporadic",
                        "transaction_type": "business",
                    },
                    "verification_method": "automatic",
                }
            }
        if off_session:
            # P-04-T07: charge the saved method now — its PAD mandate covers a debit
            params.update({"customer": customer, "payment_method": payment_method})
            params.update({"confirm": True, "off_session": True})
            if mandate:
                params["mandate"] = mandate
        return _plain(
            self._call(
                lambda: self.client.v1.payment_intents.create(
                    params=params,  # type: ignore[arg-type]
                    options={"stripe_account": account, "idempotency_key": idempotency_key},
                )
            )
        )

    def retrieve_payment_intent(self, account: str, intent: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.payment_intents.retrieve(
                    intent, options={"stripe_account": account}
                )
            )
        )

    def retrieve_balance_transaction(self, account: str, transaction: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.balance_transactions.retrieve(
                    transaction, options={"stripe_account": account}
                )
            )
        )

    def cancel_payment_intent(self, account: str, intent: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.payment_intents.cancel(
                    intent, options={"stripe_account": account}
                )
            )
        )

    def create_checkout_session(
        self,
        account: str,
        *,
        line_items: list[dict[str, Any]],
        currency: str,
        methods: list[str],
        metadata: dict[str, str],
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
        customer_email: str = "",
        client_reference_id: str = "",
        expires_at: int | None = None,
        application_fee: int = 0,
    ) -> dict[str, Any]:
        intent_data: dict[str, Any] = {"metadata": metadata}
        if application_fee > 0:
            intent_data["application_fee_amount"] = application_fee
        params: dict[str, Any] = {
            "mode": "payment",
            "currency": currency.lower(),
            "line_items": line_items,
            "payment_method_types": methods,
            "metadata": metadata,
            "payment_intent_data": intent_data,
            "success_url": success_url,
            "cancel_url": cancel_url,
        }
        if customer_email:
            params["customer_email"] = customer_email
        if client_reference_id:
            params["client_reference_id"] = client_reference_id
        if expires_at:
            params["expires_at"] = expires_at
        if "acss_debit" in methods:
            params["payment_method_options"] = {
                "acss_debit": {
                    "currency": currency.lower(),
                    "mandate_options": {
                        "payment_schedule": "sporadic",
                        "transaction_type": "business",
                    },
                    "verification_method": "automatic",
                }
            }
        return _plain(
            self._call(
                lambda: self.client.v1.checkout.sessions.create(
                    params=params,  # type: ignore[arg-type]
                    options={"stripe_account": account, "idempotency_key": idempotency_key},
                )
            )
        )

    def retrieve_checkout_session(self, account: str, session: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.checkout.sessions.retrieve(
                    session,
                    params={"expand": ["payment_intent.latest_charge"]},
                    options={"stripe_account": account},
                )
            )
        )

    def create_refund(
        self,
        account: str,
        *,
        payment_intent: str,
        amount: int,
        reason: str,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "payment_intent": payment_intent,
            "amount": amount,
            "metadata": metadata,
        }
        if reason:
            params["reason"] = reason
        return _plain(
            self._call(
                lambda: self.client.v1.refunds.create(
                    params=params,  # type: ignore[arg-type]
                    options={"stripe_account": account, "idempotency_key": idempotency_key},
                )
            )
        )

    def upload_file(
        self, account: str, *, filename: str, content: bytes, purpose: str = "dispute_evidence"
    ) -> dict[str, Any]:
        mime = "application/pdf" if filename.lower().endswith(".pdf") else "image/png"
        params: Any = {"file": (filename, content, mime), "purpose": purpose}
        return _plain(
            self._call(
                lambda: self.client.v1.files.create(
                    params=params,
                    options={"stripe_account": account},
                )
            )
        )

    def update_dispute(
        self, account: str, dispute: str, *, evidence: dict[str, Any], submit: bool
    ) -> dict[str, Any]:
        params: Any = {"evidence": evidence, "submit": submit}
        return _plain(
            self._call(
                lambda: self.client.v1.disputes.update(
                    dispute,
                    params=params,
                    options={"stripe_account": account},
                )
            )
        )

    def create_customer(
        self,
        account: str,
        *,
        name: str,
        email: str,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"name": name, "metadata": metadata}
        if email:
            params["email"] = email
        return _plain(
            self._call(
                lambda: self.client.v1.customers.create(
                    params=params,  # type: ignore[arg-type]
                    options={"stripe_account": account, "idempotency_key": idempotency_key},
                )
            )
        )

    def create_setup_intent(
        self,
        account: str,
        *,
        customer: str,
        methods: list[str],
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "customer": customer,
            "payment_method_types": methods,
            "usage": "off_session",
            "metadata": metadata,
        }
        if "acss_debit" in methods:
            params["payment_method_options"] = {
                "acss_debit": {
                    "currency": "cad",
                    "mandate_options": {
                        "payment_schedule": "sporadic",
                        "transaction_type": "business",
                    },
                    "verification_method": "automatic",
                }
            }
        return _plain(
            self._call(
                lambda: self.client.v1.setup_intents.create(
                    params=params,  # type: ignore[arg-type]
                    options={"stripe_account": account, "idempotency_key": idempotency_key},
                )
            )
        )

    def retrieve_setup_intent(self, account: str, setup_intent: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.setup_intents.retrieve(
                    setup_intent, options={"stripe_account": account}
                )
            )
        )

    def retrieve_payment_method(self, account: str, payment_method: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.payment_methods.retrieve(
                    payment_method, options={"stripe_account": account}
                )
            )
        )

    def detach_payment_method(self, account: str, payment_method: str) -> dict[str, Any]:
        return _plain(
            self._call(
                lambda: self.client.v1.payment_methods.detach(
                    payment_method, options={"stripe_account": account}
                )
            )
        )


def connect_enabled() -> bool:
    from .config import secret_key

    return bool(getattr(settings, "NUMO9_CONNECT_GATEWAY", "")) or bool(secret_key())


def gateway_for(account: Any) -> OrgPaymentGateway:
    """The gateway acting for ``account``: with its own (encrypted) key when it is a Standard
    account that has one (P-01-T05), else the platform gateway."""
    own = str(getattr(account, "secret_key", "") or "")
    if own and not getattr(settings, "NUMO9_CONNECT_GATEWAY", ""):
        return StripeConnectGateway(secret_key=own)
    return get_gateway()


def get_gateway() -> OrgPaymentGateway:
    path = getattr(settings, "NUMO9_CONNECT_GATEWAY", "")
    if path:
        gateway: OrgPaymentGateway = import_string(path)()
        return gateway
    from .config import secret_key

    if secret_key():
        return StripeConnectGateway()
    raise PaymentsUnavailable()

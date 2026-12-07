"""World for the pay-per-service tests (P-03, P-05): Lakeview CPA (the O-02 ``EngagementWorld``)
with its billing organisation's chart of accounts, its own Stripe account connected and active
(the fake gateway), its services visible in the portal, and two client organisations: Maple &
Pine Supply Co. in Ontario (owner Ana) and Bleuet Conseil inc. in Quebec (owner Lucie) — with
their charts of accounts when ``client_books``."""

from __future__ import annotations

import datetime as dt
from typing import Any

from tests.payments_helpers import FakeConnectGateway
from tests.practice_helpers import EngagementWorld

DAY = dt.date(2026, 12, 6)


def set_province(organisation: Any, province: str) -> None:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        row = get_settings(organisation)
        row.physical_province = province
        row.save()


class ShopWorld(EngagementWorld):
    def __init__(
        self, *, connect: bool = True, qst: bool = True, client_books: bool = False
    ) -> None:
        super().__init__()
        from numo9.ledger.template import load_template
        from numo9.orgsettings.models import TaxRegistration
        from numo9.practice.models import Service
        from numo9.tenancy.context import org_context, practice_context
        from tests.workspace_helpers import client_org, user

        load_template(self.books, "ON")
        set_province(self.books, "ON")
        if qst:
            from numo9.ledger.models import Account

            with org_context(self.books):
                # An Ontario chart has no QST control account: a QST-registered practice adds it.
                Account(
                    organisation=self.books,
                    code="2225",
                    name_i18n={"en-ca": "QST payable"},
                    type="liability",
                    subtype="sales_tax_control",
                    system_role="qst_payable",
                ).save()
                TaxRegistration(
                    organisation=self.books,
                    type="qst",
                    number="1234567890TQ0001",
                    effective_from=dt.date(2020, 1, 1),
                ).save()
        set_province(self.maple, "ON")
        self.lucie = user("lucie@bleuet.qc.ca", "Lucie Gagnon")
        self.bleuet = client_org(
            self.firm, "Bleuet Conseil inc.", staff=[self.sam_member], owner=self.lucie
        )
        set_province(self.bleuet, "QC")
        if client_books:  # a chart of accounts for the clients' bills (P-03-T05): ~6 s each
            load_template(self.maple, "ON")
            load_template(self.bleuet, "QC")
            # Both clients are registered: the tax on their bills is recoverable (ITC / ITR).
            for org, kinds in ((self.maple, ("rt",)), (self.bleuet, ("rt", "qst"))):
                with org_context(org):
                    for kind in kinds:
                        TaxRegistration(
                            organisation=org,
                            type=kind,
                            number="123456782RT0001" if kind == "rt" else "1234567890TQ0001",
                            effective_from=dt.date(2020, 1, 1),
                        ).save()
        with practice_context(self.firm):
            Service.objects.filter(pk__in=[self.bookkeeping.pk, self.year_end.pk]).update(
                portal_visible=True
            )
        self.bookkeeping.refresh_from_db()
        self.year_end.refresh_from_db()
        self.gateway: Any = None
        if connect:
            self.connect()

    def connect(self) -> Any:
        from numo9.payments.onboarding import apply_account
        from numo9.payments.onboarding import connect as connect_account

        gateway = connect_account(self.firm, self.admin_user)
        apply_account(
            gateway, FakeConnectGateway.set_account("account_active", gateway.stripe_account_id)
        )
        gateway.methods_enabled = ["card", "wallets", "acss_debit"]
        gateway.save(update_fields=["methods_enabled", "updated_at"])
        self.gateway = gateway
        return gateway


def checkout_event(
    w: ShopWorld, purchase: Any, kind: str = "completed", *, event_id: str = "", **changes: Any
) -> str:
    """Deliver ``checkout.session.<kind>`` for the purchase's session through the Connect
    processor (stored once, processed once); returns the processing outcome. A ``completed``
    session is paid (card) unless ``payment_status="unpaid"`` (PAD)."""
    import copy

    from numo9.payments.events import record_event
    from numo9.payments.processing import process_event
    from tests.payments_helpers import connect_event

    session = copy.deepcopy(FakeConnectGateway.sessions[purchase.checkout_session_id])
    session["status"] = "expired" if kind == "expired" else "complete"
    session["payment_status"] = {
        "completed": "paid",
        "async_payment_succeeded": "paid",
        "async_payment_failed": "unpaid",
        "expired": "unpaid",
    }[kind]
    session.pop("line_items", None)
    session.update(changes)
    row, _created = record_event(
        connect_event(
            f"checkout.session.{kind}",
            session,
            account=w.gateway.stripe_account_id,
            event_id=event_id,
        )
    )
    return process_event(row.pk)

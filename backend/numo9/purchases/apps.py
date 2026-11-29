from typing import Any

from django.apps import AppConfig


class PurchasesConfig(AppConfig):
    """Purchases (E-01…): purchase orders on the shared document base (D-01), their numbering
    and approval, goods receipts, commitments, PDF and email."""

    name = "numo9.purchases"
    label = "purchases"
    verbose_name = "Purchases"

    def ready(self) -> None:
        from django.utils.translation import gettext_lazy as _

        from numo9.contacts.merge import register_reference

        # A bill payment keeps its supplier on a merge, like the journal lines it posts (E-06-T01).
        register_reference("purchases.BillPayment", "contact", "keep", _("bill payments"))
        # A cheque keeps the payee it was written to (E-06-T06).
        register_reference("purchases.Cheque", "payee", "keep", _("cheques"))
        # Supplier bank details stay with the contact they were given for (E-06-T03): the
        # survivor's own details are not replaced by a merge.
        register_reference(
            "purchases.SupplierBankDetails", "contact", "keep", _("supplier bank details")
        )

        from numo9.banking.reconciliation.find import BILL_PAYERS

        from .bill_payments import reconcile_payer

        # Bills paid from the reconcile screen post through the bill payment service (E-06-T02).
        if reconcile_payer not in BILL_PAYERS:
            BILL_PAYERS.append(reconcile_payer)

        from .recode import register_recode_exclusions

        register_recode_exclusions()  # find & recode exclusions (C-07-T03)

        from .approvables import (
            register_bill_approvals,
            register_expense_claim_approvals,
            register_purchase_order_approvals,
        )

        register_purchase_order_approvals()  # POs in the approvals inbox (E-01-T15)
        register_bill_approvals()  # bills routed to the approver's role (E-02-T14)
        register_expense_claim_approvals()  # expense claims awaiting approval (E-04-T11)
        from .search import register_bill_search

        register_bill_search()  # bills in the global search (E-02-T16)
        from numo9.reports.drill import register_source

        from . import recurring_bills  # noqa: F401  (the "bills" generator, E-03-T02)

        # A report figure's bill lines open the bill (K-01-T05 drill-down, E-02-T10).
        register_source(
            "purchases.bill", lambda org, sid: f"/o/{org.public_id}/purchases/bills/{sid}"
        )
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import open_items  # noqa: F401  (the payables open items, K-03-T04)

        # The recurring bills and supplier credits APIs name their models (E-03-T07).
        SWEEP_FACTORIES["purchases.RecurringBillTemplate"] = _sweep_recurring_bill
        SWEEP_FACTORIES["purchases.SupplierCredit"] = _sweep_supplier_credit
        # The batch payments and cheques APIs name their models (E-06-T11).
        SWEEP_FACTORIES["purchases.PaymentBatch"] = _sweep_payment_batch
        SWEEP_FACTORIES["purchases.Cheque"] = _sweep_cheque
        # A supplier credit's journal opens the credit (E-03-T06).
        register_source(
            "purchases.supplier_credit",
            lambda org, sid: f"/o/{org.public_id}/purchases/supplier-credits/{sid}",
        )


def _sweep_supplier(organisation: Any) -> Any:
    import uuid

    from numo9.contacts.models import Contact

    supplier = Contact(
        organisation=organisation,
        display_name=f"Sweep {uuid.uuid4().hex[:8]}",
        roles=["supplier"],
    )
    supplier.save()
    return supplier


def _sweep_recurring_bill(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import RecurringBillTemplate

    with org_context(organisation):
        template = RecurringBillTemplate(
            organisation=organisation,
            name="Sweep",
            contact=_sweep_supplier(organisation),
            rrule="FREQ=MONTHLY",
            start_date=dt.date(2026, 6, 15),
        )
        template.save()
        return template


def _sweep_supplier_credit(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import SupplierCredit

    with org_context(organisation):
        credit = SupplierCredit(
            organisation=organisation,
            contact=_sweep_supplier(organisation),
            date=dt.date(2026, 6, 15),
        )
        credit.save()
        return credit


def _sweep_bank(organisation: Any) -> Any:
    import uuid

    from numo9.banking.services import create_bank_account

    return create_bank_account(
        organisation, type="chequing", display_name=f"Sweep {uuid.uuid4().hex[:8]}"
    )


def _sweep_payment_batch(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import PaymentBatch

    with org_context(organisation):
        batch = PaymentBatch(
            organisation=organisation,
            bank_account=_sweep_bank(organisation),
            method="cheque",
            payment_date=dt.date(2026, 6, 15),
        )
        batch.save()
        return batch


def _sweep_cheque(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import Cheque

    with org_context(organisation):
        cheque = Cheque(
            organisation=organisation,
            bank_account=_sweep_bank(organisation),
            number=1,
            payee=_sweep_supplier(organisation),
            payee_name="Sweep",
            date=dt.date(2026, 6, 15),
            amount=Decimal("1.00"),
        )
        cheque.save()
        return cheque

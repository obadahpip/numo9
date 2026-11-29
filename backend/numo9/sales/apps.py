from typing import Any

from django.apps import AppConfig


class SalesConfig(AppConfig):
    """Sales documents (D-03a…): invoices on the shared document base (D-01), their numbering,
    approval and posting, PDF and email."""

    name = "numo9.sales"
    label = "sales"
    verbose_name = "Sales"

    def ready(self) -> None:
        from django.utils.translation import gettext_lazy as _

        from numo9.contacts.merge import register_reference

        # A payment received and a customer credit keep their contact on a merge, like the
        # journal lines they posted (D-05-T01).
        register_reference("sales.CustomerPayment", "contact", "keep", _("payments received"))
        register_reference("sales.CustomerCredit", "contact", "keep", _("customer credits"))

        from .credit import register_invoice_exposure

        register_invoice_exposure()  # what customers owe from invoices (D-03a-T06)

        from .current import register_receivables

        register_receivables()  # statements and AR aging read current revisions (D-03b-T12)

        from .search import register_sales_search

        register_sales_search()  # invoices in the global search (D-03a-T17)
        from .search import register_quote_search

        register_quote_search()  # quotes in the global search (D-02-T16)

        from .recode import register_recode_exclusions

        register_recode_exclusions()  # find & recode exclusions (C-07-T03)

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import recurring_invoices  # noqa: F401  (the "invoices" generator, D-04-T11)

        SWEEP_FACTORIES["sales.Invoice"] = _sweep_invoice
        SWEEP_FACTORIES["sales.Quote"] = _sweep_quote  # the quotes API (D-02-T11)
        SWEEP_FACTORIES["sales.RecurringInvoiceTemplate"] = _sweep_recurring_invoice
        # The payments received API (D-05-T08).
        SWEEP_FACTORIES["sales.CustomerPayment"] = _sweep_payment
        SWEEP_FACTORIES["sales.CustomerCredit"] = _sweep_credit
        SWEEP_FACTORIES["sales.CreditNote"] = _sweep_credit_note  # the credit notes API (D-06-T08)
        SWEEP_FACTORIES["sales.ReminderLog"] = _sweep_reminder_log  # the reminders API (D-07-T09)


def _sweep_customer(organisation: Any) -> Any:
    import uuid

    from numo9.contacts.models import Contact

    customer = Contact(
        organisation=organisation,
        display_name=f"Sweep {uuid.uuid4().hex[:8]}",
        roles=["customer"],
    )
    customer.save()
    return customer


def _sweep_recurring_invoice(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import RecurringInvoiceTemplate

    with org_context(organisation):
        template = RecurringInvoiceTemplate(
            organisation=organisation,
            name="Sweep",
            contact=_sweep_customer(organisation),
            rrule="FREQ=MONTHLY",
            start_date=dt.date(2026, 6, 15),
        )
        template.save()
        return template


def _sweep_invoice(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import Invoice

    with org_context(organisation):
        customer = _sweep_customer(organisation)
        invoice = Invoice(
            organisation=organisation,
            contact=customer,
            date=dt.date(2026, 6, 15),
            due_date=dt.date(2026, 7, 15),
        )
        invoice.save()
        return invoice


def _sweep_credit_note(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import CreditNote

    with org_context(organisation):
        note = CreditNote(
            organisation=organisation,
            contact=_sweep_customer(organisation),
            date=dt.date(2026, 6, 15),
        )
        note.save()
        return note


def _sweep_quote(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .quotes import create_quote

    with org_context(organisation):
        invoice = _sweep_invoice(organisation)  # its customer
        return create_quote(
            organisation,
            contact=invoice.contact,
            date=dt.date(2026, 6, 15),
            expiry_date=dt.date(2026, 7, 15),
        )


def _sweep_payment(organisation: Any) -> Any:
    """A recorded payment (a row only: the sweep needs something to look up, not a posting)."""
    import datetime as dt
    import uuid
    from decimal import Decimal

    from numo9.banking.services import create_bank_account
    from numo9.tenancy.context import org_context

    from .models import CustomerPayment

    with org_context(organisation):
        bank = create_bank_account(
            organisation, type="chequing", display_name=f"Sweep {uuid.uuid4().hex[:8]}"
        )
        payment = CustomerPayment(
            organisation=organisation,
            contact=_sweep_customer(organisation),
            bank_account=bank,
            date=dt.date(2026, 6, 15),
            amount=Decimal("10.00"),
        )
        payment.save()
        return payment


def _sweep_credit(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import CreditSource, CustomerCredit

    with org_context(organisation):
        credit = CustomerCredit(
            organisation=organisation,
            contact=_sweep_customer(organisation),
            source=CreditSource.PREPAYMENT,
            date=dt.date(2026, 6, 15),
            amount=Decimal("10.00"),
        )
        credit.save()
        return credit


def _sweep_reminder_log(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import ReminderLog

    with org_context(organisation):
        invoice = _sweep_invoice(organisation)
        log = ReminderLog(
            organisation=organisation,
            invoice=invoice,
            contact=invoice.contact,
            offset_days=-7,
            channel="email",
            scheduled_for=dt.date(2026, 7, 8),
            status="skipped",
            reason="not_posted",
        )
        log.save()
        return log

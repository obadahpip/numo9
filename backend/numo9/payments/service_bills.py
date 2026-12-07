"""The buying organisation's side of a service purchase (P-03-T05): its bill, marked paid.

A fulfilment step (``fulfilment.FULFILMENT_STEPS``), run once the practice's invoice and payment
are posted, idempotent on ``purchase.bill_outcome``:

- **turned off** — the organisation's setting ``service_purchase_bills`` (Settings, default on) is
  off → ``disabled``, no bill;
- **no Accounting** — the organisation's package has no Accounting (the bill feature
  ``accounting.bills.write`` isn't allowed) → ``no_accounting``, no bill: the portal says so
  (P-03-T11) — the receipt stays in the practice's Documents and email;
- otherwise, in the organisation's books (E-02), **one bill** from the practice's invoice:
  supplier = the practice (a contact found by name or created as a supplier), the practice's
  invoice number as the supplier's invoice number, one line with the snapshot (description,
  quantity, unit price) on the template account "Accounting and bookkeeping fees" (row 6170, found
  by its template reference, else the first active expense account) and the **purchase** tax code
  matching the tax charged (the code whose components are the sales code's: HST ON 13 % →
  purchase.ON.standard, GST + QST → purchase.QC.standard, GST only → the 5 % GST code; out of
  scope / exempt / zero-rated → the same on the purchase side), so the input tax credits are the
  tax paid. The bill is posted like a system bill (the expense-claim reimbursement precedent,
  E-05: Dr expense / Dr ITC / Cr AP — no approver: the organisation's owner already paid it) and
  **paid at once** (E-06 ``record_payment`` + ``post_payment``) from the account set in
  ``service_purchase_paid_from`` (a bank or credit-card account) or, when empty, the
  organisation's **Stripe Clearing** account (the card payment waiting to be matched with the card
  statement). Its total must equal what was paid. ``recorded`` with the bill's number.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context, practice_context

from .models import BillOutcome, ServicePurchase

logger = logging.getLogger("numo9.payments")
FEES_ROW = "6170"
BILL_FEATURE = "accounting.bills.write"
CARD_REASON = "Paid by card through Stripe Checkout (service purchase)"
SOURCE_TYPE = "payments.service_purchase"


def wants_bill(organisation: Any) -> str:
    """``""`` when a bill is made, else the ``BillOutcome`` saying why not."""
    from numo9.catalogue.entitlements import get_resolver
    from numo9.orgsettings.service import get_settings

    if not get_settings(organisation).service_purchase_bills:
        return BillOutcome.DISABLED
    if not get_resolver().allows(organisation, BILL_FEATURE):
        return BillOutcome.NO_ACCOUNTING
    return ""


def fees_account(organisation: Any) -> Any:
    from numo9.ledger.models import Account, AccountStatus, AccountType
    from numo9.ledger.template import DEFAULT_TEMPLATE, get_template

    ref = f"{get_template(DEFAULT_TEMPLATE).key}:{FEES_ROW}"
    live = Account.objects.filter(deleted_at__isnull=True, status=AccountStatus.ACTIVE)
    found = live.filter(template_ref=ref).order_by("id").first()
    return found or live.filter(type=AccountType.EXPENSE).order_by("code").first()


def purchase_code(sales_key: str, day: Any, organisation: Any) -> Any:
    """The purchase code version whose components are those of the sales code ``sales_key``."""
    from numo9.tax.resolver import codes_available

    suffix = sales_key.split(".", 1)[1] if "." in sales_key else sales_key
    if suffix in ("out_of_scope", "exempt", "zero_rated"):
        same = codes_available("purchase", day, organisation).filter(code=f"purchase.{suffix}")
        return same.first()
    sales = codes_available("sales", day, organisation).filter(code=sales_key).first()
    if sales is None:
        return None
    wanted = sorted(link.component.key for link in sales.components.select_related("component"))
    province = sales_key.split(".")[1]
    candidates = list(
        codes_available("purchase", day, organisation)
        .filter(code__endswith=".standard")
        .prefetch_related("components__component")
    )
    candidates.sort(key=lambda code: (code.code != f"purchase.{province}.standard", code.code))
    for code in candidates:
        if sorted(link.component.key for link in code.components.all()) == wanted:
            return code
    return None


def supplier_of(organisation: Any, purchase: ServicePurchase) -> Any:
    from numo9.contacts.models import Contact

    name = purchase.practice.name
    found = Contact.objects.filter(display_name=name, deleted_at__isnull=True).first()
    if found is not None:
        if "supplier" not in (found.roles or []):
            found.roles = [*found.roles, "supplier"]
            found.save()
        return found
    contact = Contact(organisation=organisation, display_name=name, roles=["supplier"])
    contact.save()
    return contact


def paid_from(organisation: Any) -> Any:
    from numo9.orgsettings.service import get_settings

    from .accounts import clearing_account_of

    chosen = get_settings(organisation).service_purchase_paid_from
    if chosen is not None and chosen.deleted_at is None and not chosen.is_archived:
        return chosen
    return clearing_account_of(organisation)


def record_bill(purchase: ServicePurchase) -> Any:
    """Make, post and pay the organisation's bill (module docstring); returns it."""
    from numo9.audit import service as audit
    from numo9.contacts.models import organisation_today
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.orgsettings.models import DocType, LockModule
    from numo9.orgsettings.numbering import allocate_number
    from numo9.purchases.bill_payments import post_payment, record_payment
    from numo9.purchases.bill_posting import bill_spec
    from numo9.purchases.bills import bill_preview, store_figures
    from numo9.purchases.models import Bill, BillLine, BillStatus

    organisation = purchase.organisation
    day = organisation_today(organisation)
    with acting_as(None):
        bill = Bill(
            organisation=organisation,
            contact=supplier_of(organisation, purchase),
            date=day,
            due_date=day,
            currency=purchase.currency,
            supplier_invoice_no=purchase.invoice_number[:40],
            reference=purchase.description[:255],
            notes=_("Bought in the portal from %(practice)s and paid by card or debit.")
            % {"practice": purchase.practice.name},
        )
        bill.save()
        BillLine(
            organisation=organisation,
            document=bill,
            position=0,
            description=purchase.description,
            quantity=purchase.quantity,
            unit_price=purchase.unit_price,
            account=fees_account(organisation),
            tax_code=purchase_code(purchase.tax_code, day, organisation),
        ).save()
        shown = bill_preview(bill)
        if not shown.complete or Decimal(shown.result.total).quantize(Decimal("0.01")) != (
            purchase.total
        ):
            raise ValueError(
                f"the bill comes to {shown.result.total}, the purchase paid {purchase.total}"
            )
        store_figures(bill, shown.result)
        bill.number = allocate_number(DocType.BILL, organisation)
        entry = post_journal(
            bill_spec(bill, shown),
            organisation=organisation,
            user=None,
            module=LockModule.AP,
        )
        bill.status = BillStatus.AWAITING_PAYMENT
        bill.journal_entry = entry
        bill.approved_at = timezone.now()
        bill.save()
        audit.record(
            "purchases.bill.service_purchase_posted",
            obj=bill,
            changes={"status": [BillStatus.DRAFT, BillStatus.AWAITING_PAYMENT]},
            meta={
                "number": bill.number,
                "practice": purchase.practice.name,
                "purchase": str(purchase.public_id),
                "total": f"{bill.total:.2f}",
            },
        )
    payment = record_payment(
        bill,
        paid_from(organisation),
        day,
        purchase.total,
        None,
        discount=Decimal("0.00"),
        reference=f"Stripe {purchase.payment_intent_id}"[:100],
    )
    post_payment(payment, None, override_reason=CARD_REASON)
    bill.refresh_from_db()
    return bill


def bill_step(purchase: ServicePurchase) -> None:
    """The fulfilment step (module docstring): once per purchase."""
    if purchase.bill_outcome:
        return
    organisation = purchase.organisation
    with org_context(organisation):
        outcome = wants_bill(organisation)
        bill = None if outcome else record_bill(purchase)
    with practice_context(purchase.practice):
        purchase.bill = bill
        purchase.bill_number = str(getattr(bill, "number", "") or "")[:40]
        purchase.bill_outcome = outcome or BillOutcome.RECORDED
        purchase.save(update_fields=["bill", "bill_number", "bill_outcome", "updated_at"])
    logger.info(
        "payments.service_purchase.bill",
        extra={"purchase": str(purchase.public_id), "outcome": purchase.bill_outcome},
    )


def register() -> None:
    from .fulfilment import FULFILMENT_STEPS

    if bill_step not in FULFILMENT_STEPS:
        FULFILMENT_STEPS.append(bill_step)

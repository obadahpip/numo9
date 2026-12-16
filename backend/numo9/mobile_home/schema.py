"""OpenAPI shapes of the mobile home and Needs-you answers (drf-spectacular components the mobile
client is generated from). Documentation only: the views answer the service dicts."""

from __future__ import annotations

import copy
from typing import Any

from drf_spectacular.utils import inline_serializer
from rest_framework import serializers

from .home import NAMES
from .needs_you import TYPES

S = serializers


def _many(child: Any, **kw: Any) -> S.ListField:
    """A list of ``child`` (a fresh copy: a field instance is bound to one parent only)."""
    return S.ListField(child=copy.deepcopy(child), **kw)


STATES = ("ok", "gated", "forbidden", "error")


def _obj(component: str, /, allow_null: bool = False, **fields: Any) -> Any:
    return inline_serializer(name=component, fields=fields, allow_null=allow_null)


def _money(**kw: Any) -> S.CharField:
    return S.CharField(help_text="Decimal string, 2 places (never a float).", **kw)


def _widget(component: str, /, **fields: Any) -> Any:
    """A K-05 widget body: ``widget``, ``as_of``, ``computed_at``, ``href`` + its own fields."""
    return _obj(
        component,
        widget=S.CharField(),
        as_of=S.DateField(),
        computed_at=S.DateTimeField(),
        href=S.CharField(help_text="Web path of the report the figure comes from."),
        **fields,
    )


Gate = _obj(
    "MobileGate",
    feature=S.CharField(),
    product=S.CharField(),
    product_name=S.CharField(),
    packages=_many(_obj("MobileGatePackage", code=S.CharField(), name=S.CharField())),
    detail=S.CharField(),
)
Forbidden = _obj("MobileForbidden", permission=S.CharField(), detail=S.CharField())
SectionError = _obj("MobileSectionError", code=S.CharField(), detail=S.CharField())

BankAccount = _obj(
    "MobileBankAccount",
    id=S.UUIDField(),
    name=S.CharField(),
    code=S.CharField(),
    type=S.ChoiceField(
        choices=["chequing", "savings", "cash", "credit_card", "line_of_credit", "loan"]
    ),
    currency=S.CharField(),
    balance=_money(),
    statement_balance=_money(allow_null=True),
    statement_date=S.DateField(allow_null=True),
    in_cash=S.BooleanField(),
    negative=S.BooleanField(),
    href=S.CharField(),
    exception_href=S.CharField(allow_null=True),
)
BankCash = _widget(
    "MobileBankAccountsData",
    accounts=_many(BankAccount),
    total=_money(),
    cash_definition=_many(S.CharField()),
    negative=S.IntegerField(),
)
Month = inline_serializer(
    name="MobileMoneyMonth",
    fields={
        "month": S.CharField(help_text="YYYY-MM"),
        "start": S.DateField(),
        "end": S.DateField(),
        "in": _money(),
        "out": _money(),
        "net": _money(),
    },
)
CashInOut = _widget(
    "MobileMoneyInOutData",
    months=_many(Month),
    total_in=_money(),
    total_out=_money(),
)
Bucket = _obj(
    "MobileAgingBucket",
    key=S.CharField(),
    label=S.CharField(),
    amount=_money(),
    count=S.IntegerField(),
)
Aged = _widget(
    "MobileAgedData",
    total=_money(),
    overdue=_money(),
    open_count=S.IntegerField(),
    overdue_count=S.IntegerField(),
    buckets=_many(Bucket),
    basis=S.CharField(),
)
TaxItem = _obj(
    "MobileTaxDueItem",
    id=S.UUIDField(),
    label=S.CharField(),
    kind=S.CharField(),
    due_date=S.DateField(),
    balance=_money(),
    overdue=S.BooleanField(),
    href=S.CharField(),
)
CountAmount = _obj("MobileCountAmount", count=S.IntegerField(), amount=_money())
TaxDue = _widget(
    "MobileTaxDueData",
    count=S.IntegerField(),
    amount=_money(),
    overdue=CountAmount,
    items=_many(TaxItem),
    refunds_expected=CountAmount,
    next_due=_obj(
        "MobileTaxNextDue",
        allow_null=True,
        id=S.UUIDField(),
        label=S.CharField(),
        kind=S.CharField(),
        due_date=S.DateField(),
        balance=_money(),
        overdue=S.BooleanField(),
        href=S.CharField(),
    ),
)
LoanPayment = _obj(
    "MobileLoanPayment",
    loan=_obj("MobileLoanRef", id=S.UUIDField(), label=S.CharField()),
    n=S.IntegerField(),
    date=S.DateField(),
    payment=_money(),
    href=S.CharField(),
)
LoanPayments = _obj(
    "MobileLoanPayments",
    count=S.IntegerField(),
    amount=_money(),
    items=_many(LoanPayment),
)
Loans = _widget(
    "MobileLoansData",
    due_this_week=LoanPayments,
    overdue=LoanPayments,
    active=_obj(
        "MobileActiveLoans",
        count=S.IntegerField(),
        items=_many(
            _obj(
                "MobileLoan",
                id=S.UUIDField(),
                label=S.CharField(),
                direction=S.CharField(),
                currency=S.CharField(),
                balance=_money(allow_null=True),
                nominal_annual_rate=S.CharField(),
                next_payment_date=S.DateField(allow_null=True),
                href=S.CharField(),
            )
        ),
    ),
)
Sku = _widget(
    "MobileSkuHighlightsData",
    period=inline_serializer(
        name="MobilePeriod", fields={"from": S.DateField(), "to": S.DateField()}
    ),
    items=_many(
        _obj(
            "MobileSkuRow",
            rank=S.IntegerField(),
            movement=S.IntegerField(allow_null=True),
            item=_obj("MobileSkuItem", code=S.CharField(), name=S.CharField()),
            margin=_money(allow_null=True),
            margin_pct=S.CharField(allow_null=True),
        )
    ),
    count=S.IntegerField(),
    total_margin=_money(),
    freshness=S.CharField(allow_null=True),
    low_stock=_obj("MobileLowStock", open=S.IntegerField(), href=S.CharField()),
)
NeedsYouCount = _obj(
    "MobileNeedsYouCount",
    count=S.IntegerField(),
    counts=S.DictField(child=S.IntegerField(), help_text=f"Per item type: {', '.join(TYPES)}."),
)

DATA: dict[str, Any] = {
    "bank_accounts": BankCash,
    "money_in_out": CashInOut,
    "invoices_owed": Aged,
    "bills_to_pay": Aged,
    "tax_due": TaxDue,
    "loans": Loans,
    "sku_highlights": Sku,
    "needs_you": NeedsYouCount,
}


def _optional(field: Any) -> Any:
    copied = copy.deepcopy(field)
    copied.required = False
    return copied


def _envelope(name: str, data: Any) -> Any:
    title = "".join(part.title() for part in name.split("_"))
    return _obj(
        f"MobileHome{title}Section",
        state=S.ChoiceField(choices=STATES),
        data=_optional(data),
        gated=_optional(Gate),
        forbidden=_optional(Forbidden),
        error=_optional(SectionError),
    )


MobileHome = _obj(
    "MobileHome",
    organisation=_obj("MobileOrganisation", id=S.UUIDField(), name=S.CharField()),
    as_of=S.DateField(),
    computed_at=S.DateTimeField(),
    sections=_obj(
        "MobileHomeSections",
        **{name: _envelope(name, DATA[name]) for name in NAMES},
    ),
)

NeedsYouItem = _obj(
    "MobileNeedsYouItem",
    type=S.ChoiceField(choices=TYPES),
    priority=S.IntegerField(help_text="1 = most urgent (the type's rank)."),
    id=S.UUIDField(),
    title=S.CharField(),
    subtitle=S.CharField(),
    amount=_money(allow_null=True),
    currency=S.CharField(),
    due_date=S.DateField(allow_null=True),
    overdue=S.BooleanField(),
    deep_link=S.CharField(help_text="App route: /org/<org id>/<kind>/<id>."),
    web_href=S.CharField(),
    meta=S.DictField(help_text="Type-specific details (limit, revision, days_left…)."),
)
NeedsYou = _obj(
    "MobileNeedsYou",
    as_of=S.DateField(),
    count=S.IntegerField(),
    counts=S.DictField(child=S.IntegerField()),
    sources=S.DictField(
        child=S.ChoiceField(choices=STATES), help_text="Per item type: ok, gated, forbidden, error."
    ),
    results=_many(NeedsYouItem),
)

LoanCard = _obj(
    "MobileLoanCard",
    id=S.UUIDField(),
    label=S.CharField(),
    lender=S.CharField(allow_null=True),
    type=S.CharField(),
    direction=S.ChoiceField(choices=("borrowed", "lent")),
    currency=S.CharField(),
    status=S.CharField(),
    is_revolving=S.BooleanField(),
    principal=_money(allow_null=True),
    balance=S.CharField(
        help_text="Decimal string: FN-01 balance = the loan account's GL balance (FN-03 postings)."
    ),
    nominal_annual_rate=S.CharField(help_text='Percentage points, 4 places ("6.9900").'),
    next_payment_date=S.DateField(allow_null=True),
    next_payment=_money(allow_null=True),
    maturity=S.DateField(allow_null=True),
    interest_ytd=S.CharField(
        help_text="Decimal string: FN-05 interest report, accrued, financial year to date."
    ),
    principal_repaid=_money(allow_null=True),
    progress=S.CharField(
        allow_null=True, help_text="Share of the principal repaid, 0.0000-1.0000."
    ),
    href=S.CharField(),
)
MobileLoans = _obj(
    "MobileLoans",
    as_of=S.DateField(),
    year_start=S.DateField(),
    count=S.IntegerField(),
    loans=_many(LoanCard),
)


# ---- Approvals tab (Y-02-T24…T27, ``approvals``) ------------------------------------------------

Person = _obj("MobileApprovalPerson", allow_null=True, id=S.UUIDField(), name=S.CharField())
BILL_BLOCKED = ("self", "not_routed", "no_limit", "limit")
CLAIM_BLOCKED = ("self", "no_limit", "limit")

BILL_ROW: dict[str, Any] = {
    "id": S.UUIDField(),
    "number": S.CharField(help_text="Numo9's number; empty until approved."),
    "supplier": _obj("MobileApprovalSupplier", id=S.UUIDField(), name=S.CharField()),
    "supplier_invoice_no": S.CharField(),
    "date": S.DateField(),
    "due_date": S.DateField(allow_null=True),
    "overdue": S.BooleanField(),
    "amount": _money(),
    "currency": S.CharField(),
    "submitted_at": S.DateTimeField(allow_null=True),
    "submitted_by": copy.deepcopy(Person),
    "created_by": copy.deepcopy(Person),
    "mine": S.BooleanField(help_text="I wrote or submitted it."),
    "can_approve": S.BooleanField(),
    "blocked": S.ChoiceField(choices=BILL_BLOCKED, allow_null=True),
    "limit": _money(allow_null=True),  # my bill approval limit (A-03); null: none
    "routing": S.CharField(help_text="The routing explanation (E-02-T07); empty without a rule."),
    "duplicates": S.IntegerField(help_text="Duplicate suspects (E-02-T03)."),
    "duplicate_message": S.CharField(allow_null=True),
    "match": S.ChoiceField(choices=("none", "green", "amber", "red")),
    "purchase_order": _obj(
        "MobileApprovalPurchaseOrder", allow_null=True, id=S.UUIDField(), number=S.CharField()
    ),
    "deep_link": S.CharField(),
    "web_href": S.CharField(),
}
BillApprovalRow = _obj("MobileBillApprovalRow", **copy.deepcopy(BILL_ROW))
ClaimApprovalRow = _obj(
    "MobileClaimApprovalRow",
    id=S.UUIDField(),
    number=S.CharField(),
    title=S.CharField(),
    claimant=copy.deepcopy(Person),
    amount=_money(),
    currency=S.CharField(),
    submitted_at=S.DateTimeField(allow_null=True),
    receipts=S.IntegerField(),
    mine=S.BooleanField(help_text="My own claim (claimant, writer or submitter)."),
    can_approve=S.BooleanField(),
    blocked=S.ChoiceField(choices=CLAIM_BLOCKED, allow_null=True),
    limit=_money(allow_null=True),
    deep_link=S.CharField(),
    web_href=S.CharField(),
)


def _approval_section(component: str, row: Any) -> Any:
    return _obj(
        component,
        state=S.ChoiceField(choices=STATES),
        limit=_money(allow_null=True),
        count=S.IntegerField(),
        results=_many(row),
        gated=_optional(Gate),
        forbidden=_optional(Forbidden),
        error=_optional(SectionError),
    )


Approvals = _obj(
    "MobileApprovals",
    as_of=S.DateField(),
    bills=_optional(_approval_section("MobileBillApprovals", BillApprovalRow)),
    expense_claims=_optional(_approval_section("MobileClaimApprovals", ClaimApprovalRow)),
)
BillHistoryEvent = _obj(
    "MobileBillHistoryEvent",
    id=S.UUIDField(),
    at=S.DateTimeField(),
    action=S.CharField(),
    verb=S.CharField(help_text="created, updated, submitted, approved, rejected, voided…"),
    label=S.CharField(),
    actor=S.CharField(help_text="Empty for Numo9 itself."),
    reason=S.CharField(allow_null=True),
)
BillApproval = _obj(
    "MobileBillApproval",
    id=S.UUIDField(),
    # Same component as the list rows (one class, so the schema has one MobileBillApprovalRow).
    approval=type(BillApprovalRow)(allow_null=True),
    history=_many(BillHistoryEvent),
)

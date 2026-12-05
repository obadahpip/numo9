"""Chart of accounts (C-01): account types, sub-types, system roles, GIFI master list, accounts.

``Account`` (C-01-T02) is an organisation record (``OrgOwnedModel``) with every change in the audit
log (``AuditedModel``):

- ``code`` — unique per organisation, case-insensitive (database constraint), 1–10 characters;
  the Canadian template uses consistent 4-digit codes. Everything that refers to an account does
  it by foreign key (id), never by code, so renumbering (C-01-T07) is a change of this one field;
- ``name_i18n`` — the name per language (``{"en-ca": …, "fr-ca": …}``); ``name`` reads it in the
  active language and falls back to English (French names arrive with Phase 6);
- ``type`` (Asset, Liability, Equity, Revenue, Expense) and ``subtype`` — the sub-type decides the
  type (``SUBTYPE_TYPE``); the database refuses a sub-type outside its type;
- ``parent`` — sub-accounts (C-01-T03): depth ≤ 4, same type as the parent, posting only to leaf
  accounts (``numo9.ledger.tree``);
- ``system_role`` — the account the engine posts to for a role (AR, AP, GST/HST payable…): one
  account per role per organisation (database constraint); a system account can't be archived or
  deleted and its role, type and sub-type never change (C-01-T06, ``numo9.ledger.guards``);
- ``is_bank`` — true for every Bank sub-type account; liabilities (credit card, line of credit,
  loan) may also be bank accounts (F-01);
- ``gifi`` — the CRA GIFI code (``GifiCode``, C-01-T04), validated against the seeded list:
  never a total line, and in a section that fits the account's type;
- ``require_contact`` / ``require_tracking`` / ``require_attachment`` — enforced on journal lines
  by C-03 (gap-46); ``require_project`` (J-01-T04) the same way;
- ``itc_restriction_pct`` — the share of an ITC/ITR that may be claimed on this account's
  purchases (50 for meals and entertainment, G-01-T05); null = the tax code's rule;
- ``default_tax_key`` — the default sales/purchase tax code key, resolved to a G-01 tax code in
  Phase 1 (``purchase.ON.standard``, ``purchase.exempt``… — see ``numo9.ledger.template``);
- ``status`` — active or archived (accounts are archived, never deleted: C-01-T08);
- ``template_ref`` — the template row the account was created from (``ca_v1:1100``): a stable key
  that survives renumbering, for code that must find "the template's payment fees account".
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.orgsettings.locks import LockGuardMixin
from numo9.tenancy.managers import OrgScopedManager
from numo9.tenancy.models import OrgOwnedModel

# ---- types and sub-types -------------------------------------------------------------------


class AccountType(models.TextChoices):
    ASSET = "asset", _("Asset")
    LIABILITY = "liability", _("Liability")
    EQUITY = "equity", _("Equity")
    REVENUE = "revenue", _("Revenue")
    EXPENSE = "expense", _("Expense")


class AccountSubtype(models.TextChoices):
    # Asset
    CURRENT_ASSET = "current_asset", _("Current asset")
    BANK = "bank", _("Bank")
    INVENTORY = "inventory", _("Inventory")
    PREPAYMENT = "prepayment", _("Prepayment")
    FIXED_ASSET = "fixed_asset", _("Fixed asset")
    ACCUMULATED_AMORTISATION = "accumulated_amortisation", _("Accumulated amortization")
    NON_CURRENT_ASSET = "non_current_asset", _("Non-current asset")
    INTANGIBLE = "intangible", _("Intangible asset")
    # Liability
    CURRENT_LIABILITY = "current_liability", _("Current liability")
    SALES_TAX_CONTROL = "sales_tax_control", _("Sales tax control")
    PAYROLL_LIABILITY = "payroll_liability", _("Payroll liability")
    NON_CURRENT_LIABILITY = "non_current_liability", _("Non-current liability")
    # Equity
    SHARE_CAPITAL = "share_capital", _("Share capital")
    RETAINED_EARNINGS = "retained_earnings", _("Retained earnings")
    CURRENT_YEAR_EARNINGS = "current_year_earnings", _("Current year earnings")
    DIVIDENDS = "dividends", _("Dividends")
    OTHER_EQUITY = "other_equity", _("Other equity")
    # Revenue
    REVENUE = "revenue", _("Revenue")
    OTHER_INCOME = "other_income", _("Other income")
    # Expense
    COST_OF_SALES = "cost_of_sales", _("Cost of sales")
    OPERATING_EXPENSE = "operating_expense", _("Operating expense")
    AMORTISATION = "amortisation", _("Amortization")
    INCOME_TAX = "income_tax", _("Income tax")
    OTHER_EXPENSE = "other_expense", _("Other expense")


T, S = AccountType, AccountSubtype

#: The type each sub-type belongs to (its "type family").
SUBTYPE_TYPE: dict[str, str] = {
    **dict.fromkeys(
        (
            S.CURRENT_ASSET,
            S.BANK,
            S.INVENTORY,
            S.PREPAYMENT,
            S.FIXED_ASSET,
            S.ACCUMULATED_AMORTISATION,
            S.NON_CURRENT_ASSET,
            S.INTANGIBLE,
        ),
        T.ASSET,
    ),
    **dict.fromkeys(
        (S.CURRENT_LIABILITY, S.SALES_TAX_CONTROL, S.PAYROLL_LIABILITY, S.NON_CURRENT_LIABILITY),
        T.LIABILITY,
    ),
    **dict.fromkeys(
        (
            S.SHARE_CAPITAL,
            S.RETAINED_EARNINGS,
            S.CURRENT_YEAR_EARNINGS,
            S.DIVIDENDS,
            S.OTHER_EQUITY,
        ),
        T.EQUITY,
    ),
    **dict.fromkeys((S.REVENUE, S.OTHER_INCOME), T.REVENUE),
    **dict.fromkeys(
        (S.COST_OF_SALES, S.OPERATING_EXPENSE, S.AMORTISATION, S.INCOME_TAX, S.OTHER_EXPENSE),
        T.EXPENSE,
    ),
}

#: Normal balance side per type; contra sub-types (accumulated amortization) are the exception.
NORMAL_SIDE: dict[str, str] = {
    T.ASSET: "debit",
    T.EXPENSE: "debit",
    T.LIABILITY: "credit",
    T.EQUITY: "credit",
    T.REVENUE: "credit",
}
CONTRA_SUBTYPES: frozenset[str] = frozenset({S.ACCUMULATED_AMORTISATION})

#: Sub-types that may be bank accounts (F-01): every Bank account, and liabilities such as a
#: credit card, a line of credit or a loan.
BANK_CAPABLE_SUBTYPES: frozenset[str] = frozenset(
    {S.BANK, S.CURRENT_LIABILITY, S.NON_CURRENT_LIABILITY}
)


class SystemRole(models.TextChoices):
    """Accounts the engine posts to by role. One account per role per organisation."""

    AR = "ar", _("Accounts receivable")
    AP = "ap", _("Accounts payable")
    GST_HST_PAYABLE = "gst_hst_payable", _("GST/HST payable")
    ITC_RECEIVABLE = "itc_receivable", _("GST/HST receivable (ITCs)")
    PST_PAYABLE = "pst_payable", _("PST payable")
    QST_PAYABLE = "qst_payable", _("QST payable")
    QST_ITR = "qst_itr", _("QST receivable (ITRs)")
    RETAINED_EARNINGS = "retained_earnings", _("Retained earnings")
    CURRENT_YEAR_EARNINGS = "current_year_earnings", _("Current year earnings")
    ROUNDING = "rounding", _("Rounding")
    SUSPENSE_CONVERSION = "suspense_conversion", _("Conversion balances suspense")
    UNPAID_EXPENSE_CLAIMS = "unpaid_expense_claims", _("Unpaid expense claims")
    WAGES_PAYABLE = "wages_payable", _("Wages payable")
    CPP_PAYABLE = "cpp_payable", _("CPP payable")
    QPP_PAYABLE = "qpp_payable", _("QPP payable")
    EI_PAYABLE = "ei_payable", _("EI payable")
    QPIP_PAYABLE = "qpip_payable", _("QPIP payable")
    INCOME_TAX_WITHHELD = "income_tax_withheld", _("Income tax withheld")
    VACATION_PAYABLE = "vacation_payable", _("Vacation pay payable")
    WORKERS_COMP_PAYABLE = "workers_comp_payable", _("Workers' compensation payable")
    EHT_PAYABLE = "eht_payable", _("Employer health tax payable")
    INVENTORY = "inventory", _("Inventory")
    FX_GAIN_LOSS = "fx_gain_loss", _("Foreign exchange gain or loss")
    HOLDBACK_PAYABLE = "holdback_payable", _("Holdbacks payable")
    SALES_DISCOUNTS = "sales_discounts", _("Sales discounts given")
    PURCHASE_DISCOUNTS = "purchase_discounts", _("Purchase discounts received")
    # The CCA claim (I-03-T14): the tax book's CCA expense and accumulated CCA, created on the
    # first posted claim (``numo9.assets.cca_posting.cca_accounts``).
    CCA_EXPENSE = "cca_expense", _("Capital cost allowance (tax book)")
    ACCUMULATED_CCA = "accumulated_cca", _("Accumulated CCA (tax book)")
    # Disposals (I-05-T04): the proceeds of a disposed asset wait in the clearing account until
    # the invoice or receive money coded to it clears them; the book gain or loss on disposal.
    DISPOSAL_CLEARING = "disposal_clearing", _("Asset disposal proceeds clearing")
    DISPOSAL_GAIN_LOSS = "disposal_gain_loss", _("Gain or loss on disposal of assets")


R = SystemRole

#: The sub-types a system account may have (the role decides how the engine posts to it).
ROLE_SUBTYPES: dict[str, frozenset[str]] = {
    R.AR: frozenset({S.CURRENT_ASSET}),
    R.AP: frozenset({S.CURRENT_LIABILITY}),
    R.GST_HST_PAYABLE: frozenset({S.SALES_TAX_CONTROL}),
    R.ITC_RECEIVABLE: frozenset({S.CURRENT_ASSET}),
    R.PST_PAYABLE: frozenset({S.SALES_TAX_CONTROL}),
    R.QST_PAYABLE: frozenset({S.SALES_TAX_CONTROL}),
    R.QST_ITR: frozenset({S.CURRENT_ASSET}),
    R.RETAINED_EARNINGS: frozenset({S.RETAINED_EARNINGS}),
    R.CURRENT_YEAR_EARNINGS: frozenset({S.CURRENT_YEAR_EARNINGS}),
    R.ROUNDING: frozenset({S.OTHER_EXPENSE, S.OPERATING_EXPENSE, S.OTHER_INCOME}),
    R.SUSPENSE_CONVERSION: frozenset({S.CURRENT_LIABILITY, S.OTHER_EQUITY}),
    R.UNPAID_EXPENSE_CLAIMS: frozenset({S.CURRENT_LIABILITY}),
    R.WAGES_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.CPP_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.QPP_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.EI_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.QPIP_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.INCOME_TAX_WITHHELD: frozenset({S.PAYROLL_LIABILITY}),
    R.VACATION_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.WORKERS_COMP_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.EHT_PAYABLE: frozenset({S.PAYROLL_LIABILITY}),
    R.INVENTORY: frozenset({S.INVENTORY}),
    R.FX_GAIN_LOSS: frozenset({S.OTHER_INCOME, S.OTHER_EXPENSE}),
    R.HOLDBACK_PAYABLE: frozenset({S.CURRENT_LIABILITY}),
    # Early-payment discounts (E-07-T03): a contra-revenue and a contra-purchases account.
    R.SALES_DISCOUNTS: frozenset({S.REVENUE, S.OTHER_INCOME}),
    R.PURCHASE_DISCOUNTS: frozenset({S.COST_OF_SALES, S.OTHER_INCOME}),
    # CCA claim (I-03-T14): an amortization expense and a contra-asset, tax book only.
    R.CCA_EXPENSE: frozenset({S.AMORTISATION}),
    R.ACCUMULATED_CCA: frozenset({S.ACCUMULATED_AMORTISATION}),
    # Disposals (I-05-T04): a current liability (sales lines and receive money may use it), and
    # other income / other expense.
    R.DISPOSAL_CLEARING: frozenset({S.CURRENT_LIABILITY}),
    R.DISPOSAL_GAIN_LOSS: frozenset({S.OTHER_INCOME, S.OTHER_EXPENSE}),
}


class AccountStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    ARCHIVED = "archived", _("Archived")


class LedgerError(ValidationError):
    """A chart-of-accounts change the rules refuse; ``code`` is a stable machine-readable key."""


# ---- GIFI master list (C-01-T04) -----------------------------------------------------------


class GifiSection(models.TextChoices):
    CURRENT_ASSETS = "current_assets", _("Current assets")
    TANGIBLE_CAPITAL_ASSETS = "tangible_capital_assets", _("Tangible capital assets")
    INTANGIBLE_CAPITAL_ASSETS = "intangible_capital_assets", _("Intangible capital assets")
    LONG_TERM_ASSETS = "long_term_assets", _("Long-term assets")
    CURRENT_LIABILITIES = "current_liabilities", _("Current liabilities")
    LONG_TERM_LIABILITIES = "long_term_liabilities", _("Long-term liabilities")
    SHAREHOLDER_EQUITY = "shareholder_equity", _("Shareholder equity")
    PARTNERS_CAPITAL = "partners_capital", _("Partners' capital")
    RETAINED_EARNINGS = "retained_earnings", _("Retained earnings")
    OTHER_COMPREHENSIVE_INCOME = "other_comprehensive_income", _("Other comprehensive income")
    REVENUE = "revenue", _("Revenue")
    COST_OF_SALES = "cost_of_sales", _("Cost of sales")
    OPERATING_EXPENSES = "operating_expenses", _("Operating expenses")
    FARM_REVENUE = "farm_revenue", _("Farming revenue")
    FARM_EXPENSES = "farm_expenses", _("Farming expenses")
    EXTRAORDINARY_ITEMS_AND_TAXES = (
        "extraordinary_items_and_taxes",
        _("Extraordinary items and income taxes"),
    )


G = GifiSection

#: GIFI sections an account of each type may map to (gap-30: a mapping the T2 can use).
TYPE_GIFI_SECTIONS: dict[str, frozenset[str]] = {
    T.ASSET: frozenset(
        {
            G.CURRENT_ASSETS,
            G.TANGIBLE_CAPITAL_ASSETS,
            G.INTANGIBLE_CAPITAL_ASSETS,
            G.LONG_TERM_ASSETS,
        }
    ),
    T.LIABILITY: frozenset({G.CURRENT_LIABILITIES, G.LONG_TERM_LIABILITIES}),
    T.EQUITY: frozenset({G.SHAREHOLDER_EQUITY, G.PARTNERS_CAPITAL, G.RETAINED_EARNINGS}),
    T.REVENUE: frozenset(
        {
            G.REVENUE,
            G.FARM_REVENUE,
            G.EXTRAORDINARY_ITEMS_AND_TAXES,
            G.OTHER_COMPREHENSIVE_INCOME,
        }
    ),
    T.EXPENSE: frozenset(
        {
            G.COST_OF_SALES,
            G.OPERATING_EXPENSES,
            G.FARM_EXPENSES,
            G.EXTRAORDINARY_ITEMS_AND_TAXES,
            G.OTHER_COMPREHENSIVE_INCOME,
        }
    ),
}


class GifiSchedule(models.IntegerChoices):
    """The T2 schedules a GIFI line is reported on (G-07-T01)."""

    BALANCE_SHEET = 100, _("Schedule 100 — Balance sheet")
    INCOME_STATEMENT = 125, _("Schedule 125 — Income statement")


class GifiCode(models.Model):
    """One line of the CRA General Index of Financial Information (platform data, C-01-T04).

    Seeded from the published list (``data/gifi_rc4088_rev23.csv`` — RC4088(E) Rev. 23); every
    row records the list version and its publication date. A later CRA list adds a data
    migration: new codes are added with their version, codes the CRA drops get ``retired_in``
    (they stay, because accounts and past T2 exports refer to them).
    """

    code = models.CharField(_("code"), max_length=4, unique=True)
    description = models.CharField(_("description"), max_length=200)
    section = models.CharField(_("section"), max_length=40, choices=GifiSection.choices)
    is_summary = models.BooleanField(
        _("total line"),
        default=False,
        help_text=_("Totals and computed lines (e.g. 1599 Total current assets): never mapped."),
    )
    #: The T2 schedule the line belongs to (G-07-T01): 100 balance sheet (1000–3849), 125 income
    #: statement incl. other comprehensive income (7000–9999).
    schedule = models.PositiveSmallIntegerField(
        _("schedule"), choices=GifiSchedule.choices, default=0, db_default=0
    )
    #: How a ledger balance is reported on the line (G-07-T01): +1 the debit balance is positive
    #: (assets, expenses), −1 the credit balance is positive (liabilities, equity, revenue).
    sign = models.SmallIntegerField(_("sign"), default=1, db_default=1)
    list_version = models.CharField(_("list version"), max_length=40)
    published_on = models.DateField(_("published on"))
    retired_in = models.CharField(_("retired in list version"), max_length=40, blank=True)

    class Meta:
        ordering = ("code",)
        verbose_name = _("GIFI code")
        verbose_name_plural = _("GIFI codes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(code__regex=r"^[0-9]{4}$"), name="ledger_gifi_code_4_digits"
            ),
            models.CheckConstraint(
                condition=models.Q(section__in=GifiSection.values),
                name="ledger_gifi_section_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(sign__in=(1, -1)), name="ledger_gifi_sign_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.description}"

    @property
    def is_assignable(self) -> bool:
        return not self.is_summary and not self.retired_in


# ---- accounts --------------------------------------------------------------------------------

#: An account code: 1–10 letters, digits, "." or "-", starting with a letter or digit.
ACCOUNT_CODE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.\-]{0,9}$")
NAME_MAX = 150
SOURCE_LANGUAGE = "en-ca"


def _subtype_matches_type() -> models.Q:
    condition = models.Q()
    for type_ in AccountType.values:
        subtypes = [s for s, t in SUBTYPE_TYPE.items() if t == type_]
        condition |= models.Q(type=type_, subtype__in=subtypes)
    return condition


class AccountQuerySet(models.QuerySet["Account"]):
    def delete(self) -> tuple[int, dict[str, int]]:
        from .guards import refuse_bulk_delete

        refuse_bulk_delete(self)
        return super().delete()

    def active(self) -> AccountQuerySet:
        return self.filter(status=AccountStatus.ACTIVE, deleted_at__isnull=True)


#: Organisation-scoped (A-01-T04) with the account queryset's guards and helpers.
AccountManager = OrgScopedManager.from_queryset(AccountQuerySet)


class Account(AuditedModel, OrgOwnedModel):
    code = models.CharField(_("code"), max_length=10)
    name_i18n = models.JSONField(
        _("name"),
        default=dict,
        help_text=_('The name per language, e.g. {"en-ca": "Chequing account"}.'),
    )
    description = models.TextField(_("description"), blank=True)
    type = models.CharField(_("type"), max_length=16, choices=AccountType.choices)
    subtype = models.CharField(_("sub-type"), max_length=32, choices=AccountSubtype.choices)
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
        verbose_name=_("parent account"),
    )
    system_role = models.CharField(
        _("system role"), max_length=32, choices=SystemRole.choices, blank=True, default=""
    )
    is_bank = models.BooleanField(_("bank account"), default=False)
    gifi = models.ForeignKey(
        GifiCode,
        to_field="code",
        db_column="gifi_code",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("GIFI code"),
    )
    require_contact = models.BooleanField(_("require a contact"), default=False)
    require_tracking = models.BooleanField(_("require a tracking category"), default=False)
    require_attachment = models.BooleanField(_("require an attachment"), default=False)
    #: Every line on the account needs a project (J-01-T04, gap #46): job costs, project revenue.
    require_project = models.BooleanField(_("require a project"), default=False, db_default=False)
    default_tax_key = models.CharField(_("default tax code"), max_length=60, blank=True)
    #: Share of the input tax credit (and QST refund) that may be claimed on purchases posted to
    #: this account, e.g. 50 for meals and entertainment (G-01-T05); null = the tax code's rule.
    itc_restriction_pct = models.DecimalField(
        _("claimable ITC %"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    status = models.CharField(
        _("status"), max_length=16, choices=AccountStatus.choices, default=AccountStatus.ACTIVE
    )
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)
    template_ref = models.CharField(_("template row"), max_length=40, blank=True)

    objects: ClassVar[Any] = AccountManager()

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"archived_at"})

    class Meta:
        ordering = ("code",)
        verbose_name = _("account")
        verbose_name_plural = _("accounts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation", Lower("code"), name="ledger_account_code_unique_per_org"
            ),
            models.UniqueConstraint(
                fields=("organisation", "system_role"),
                condition=~models.Q(system_role=""),
                name="ledger_account_one_per_system_role",
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=AccountType.values), name="ledger_account_type_valid"
            ),
            models.CheckConstraint(
                condition=_subtype_matches_type(), name="ledger_account_subtype_in_type"
            ),
            models.CheckConstraint(
                condition=models.Q(system_role="") | models.Q(system_role__in=SystemRole.values),
                name="ledger_account_system_role_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AccountStatus.values),
                name="ledger_account_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(subtype=S.BANK) | models.Q(is_bank=True),
                name="ledger_account_bank_subtype_is_bank",
            ),
            models.CheckConstraint(
                condition=models.Q(is_bank=False) | models.Q(subtype__in=BANK_CAPABLE_SUBTYPES),
                name="ledger_account_is_bank_subtype",
            ),
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("pk")), name="ledger_account_not_own_parent"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "parent"), name="ledger_account_parent_idx"),
            models.Index(fields=("organisation", "type", "code"), name="ledger_account_type_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"

    # ---- names ---------------------------------------------------------------------------

    @property
    def name(self) -> str:
        return self.name_in(translation.get_language() or SOURCE_LANGUAGE)

    def name_in(self, language: str) -> str:
        names = self.name_i18n or {}
        return str(names.get(language.lower()) or names.get(SOURCE_LANGUAGE) or "")

    def set_name(self, name: str, language: str = SOURCE_LANGUAGE) -> None:
        self.name_i18n = {**(self.name_i18n or {}), language.lower(): name.strip()}

    # ---- derived -------------------------------------------------------------------------

    @property
    def is_system(self) -> bool:
        return bool(self.system_role)

    @property
    def is_archived(self) -> bool:
        return self.status == AccountStatus.ARCHIVED

    @property
    def normal_side(self) -> str:
        side = NORMAL_SIDE[self.type]
        if self.subtype in CONTRA_SUBTYPES:
            return "credit" if side == "debit" else "debit"
        return side

    def role_label(self) -> str:
        return str(SystemRole(self.system_role).label) if self.system_role else ""

    # ---- validation and save -------------------------------------------------------------

    def clean(self) -> None:
        from .guards import check_system_role_rules
        from .tree import check_tree_rules

        self._validate_fields()
        check_system_role_rules(self)
        check_tree_rules(self)

    def _validate_fields(self) -> None:
        self.code = (self.code or "").strip()
        if not ACCOUNT_CODE.match(self.code):
            raise LedgerError(
                _(
                    "An account code is 1 to 10 letters, digits, dots or dashes, starting with a "
                    "letter or a digit (e.g. 6100)."
                ),
                code="ledger.account.code_invalid",
            )
        name = self.name_in(SOURCE_LANGUAGE).strip()
        if not name:
            raise LedgerError(_("Give the account a name."), code="ledger.account.name_required")
        if any(len(str(value)) > NAME_MAX for value in (self.name_i18n or {}).values()):
            raise LedgerError(
                _("An account name is at most %(max)d characters."),
                code="ledger.account.name_too_long",
                params={"max": NAME_MAX},
            )
        if self.subtype not in SUBTYPE_TYPE:
            raise LedgerError(_("Choose a sub-type."), code="ledger.account.subtype_invalid")
        if not self.type:
            self.type = SUBTYPE_TYPE[self.subtype]
        if SUBTYPE_TYPE[self.subtype] != self.type:
            raise LedgerError(
                _("The sub-type %(subtype)s belongs to %(type)s accounts."),
                code="ledger.account.subtype_type_mismatch",
                params={
                    "subtype": AccountSubtype(self.subtype).label,
                    "type": AccountType(SUBTYPE_TYPE[self.subtype]).label,
                },
            )
        if self.subtype == S.BANK:
            self.is_bank = True
        if self.is_bank and self.subtype not in BANK_CAPABLE_SUBTYPES:
            raise LedgerError(
                _(
                    "Only Bank accounts and liabilities (credit card, line of credit, loan) can "
                    "be bank accounts."
                ),
                code="ledger.account.bank_subtype",
            )
        if self.gifi_id is not None:
            self._validate_gifi()

    def _validate_gifi(self) -> None:
        gifi = GifiCode.objects.filter(code=self.gifi_id).first()
        if gifi is None:
            raise LedgerError(
                _("%(code)s is not a GIFI code on the CRA list."),
                code="ledger.account.gifi_unknown",
                params={"code": self.gifi_id},
            )
        if not gifi.is_assignable:
            raise LedgerError(
                _("%(code)s %(description)s is a total line: choose the GIFI code of the item."),
                code="ledger.account.gifi_total",
                params={"code": gifi.code, "description": gifi.description},
            )
        if gifi.section not in TYPE_GIFI_SECTIONS[self.type]:
            raise LedgerError(
                _("GIFI %(code)s is in %(section)s: it doesn't fit a %(type)s account."),
                code="ledger.account.gifi_section",
                params={
                    "code": gifi.code,
                    "section": GifiSection(gifi.section).label,
                    "type": AccountType(self.type).label.lower(),
                },
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        if self.status == AccountStatus.ARCHIVED and self.archived_at is None:
            self.archived_at = timezone.now()
        elif self.status == AccountStatus.ACTIVE:
            self.archived_at = None
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        from .guards import refuse_delete

        refuse_delete(self)
        return super().delete(*args, **kwargs)

    def soft_delete(self) -> None:
        from .guards import refuse_delete

        refuse_delete(self)
        super().soft_delete()


# ---- journals (C-02, ADR-0003) -------------------------------------------------------------


class JournalStatus(models.TextChoices):
    """Draft → Awaiting approval → Posted → Reversed (explicit transitions, C-02-T09)."""

    DRAFT = "draft", _("Draft")
    AWAITING_APPROVAL = "awaiting_approval", _("Awaiting approval")
    POSTED = "posted", _("Posted")
    REVERSED = "reversed", _("Reversed")


#: Entries whose rows can't change any more (append-only, C-02-T04).
LOCKED_STATUSES: frozenset[str] = frozenset({JournalStatus.POSTED, JournalStatus.REVERSED})


class Book(models.TextChoices):
    """Which book a journal line belongs to (ADR-0003 §1).

    The accounting book is the lines with ``both`` or ``accounting``; the tax book the lines with
    ``both`` or ``tax``. An ordinary transaction is all ``both``; a book-tax difference (CCA vs.
    book amortization) is an extra balanced pair in one book only.
    """

    BOTH = "both", _("Both books")
    ACCOUNTING = "accounting", _("Accounting book")
    TAX = "tax", _("Tax book")


class JournalType(models.TextChoices):
    """What posted the entry; modules add their own types (kept open at the database)."""

    MANUAL = "manual", _("Manual journal")
    SALES = "sales", _("Sales")
    PURCHASE = "purchase", _("Purchases")
    PAYMENT = "payment", _("Payment")
    PAYROLL = "payroll", _("Payroll")
    OPENING = "opening", _("Opening balance")
    ADJUSTMENT = "adjustment", _("Adjustment")
    REVERSAL = "reversal", _("Reversal")
    BANK = "bank", _("Bank transaction")
    TRANSFER = "transfer", _("Transfer")
    # Finance module (FN-03-T02): loan postings, each journal linked to its loan (source
    # ``finance.loan``) and, for a payment, to the schedule line it posted.
    LOAN_DISBURSEMENT = "loan_disbursement", _("Loan disbursement")
    LOAN_PAYMENT = "loan_payment", _("Loan payment")
    LOAN_ACCRUAL = "loan_accrual", _("Loan interest accrual")
    # Fixed assets (I-05-T04): the disposal of an asset (source ``assets.disposal``).
    ASSET_DISPOSAL = "asset_disposal", _("Asset disposal")


class JournalCategory(models.TextChoices):
    """The plan's journal type (C-03-T01): what kind of accounting entry a journal is.

    (``JournalType`` above says what *posted* it — manual, sales, payroll…; this classifies the
    entry itself, for people and reports.) General, Adjusting, Reclass and Tax adjustment are
    chosen by people; Closing (the year-end process, C-06), Payroll and Depreciation are given by
    the modules that post them and are never offered in a picker (``SELECTABLE_CATEGORIES``).
    """

    GENERAL = "general", _("General")
    ADJUSTING = "adjusting", _("Adjusting")
    RECLASS = "reclass", _("Reclass")
    TAX_ADJUSTMENT = "tax_adjustment", _("Tax adjustment")
    CLOSING = "closing", _("Closing")
    PAYROLL = "payroll", _("Payroll")
    DEPRECIATION = "depreciation", _("Depreciation")


#: Journal types a person may choose; the others are set by the system (C-03-T01).
SELECTABLE_CATEGORIES: tuple[str, ...] = (
    JournalCategory.GENERAL,
    JournalCategory.ADJUSTING,
    JournalCategory.RECLASS,
    JournalCategory.TAX_ADJUSTMENT,
)
SYSTEM_CATEGORIES: frozenset[str] = frozenset(JournalCategory.values) - set(SELECTABLE_CATEGORIES)


#: numeric(18, 2): 16 digits before the decimal point, two after.
MONEY_DIGITS = 18
MONEY_PLACES = 2


class JournalLocked(LedgerError):
    """A posted or reversed journal can't change (C-02-T04); the database refuses it too."""


def _locked_error(entry: JournalEntry | None, number: int | None = None) -> JournalLocked:
    number = number if number is not None else (entry.number if entry is not None else None)
    return JournalLocked(
        _("Journal %(number)s is posted: it can't be changed or deleted. Reverse it instead."),
        code="ledger.journal.locked",
        params={"number": number if number is not None else "—"},
    )


#: Columns of an entry that may change on Posted → Reversed.
_REVERSAL_CHANGES = frozenset({"status", "updated_at"})


class JournalEntry(LockGuardMixin, AuditedModel, OrgOwnedModel):
    """One double-entry journal (C-02-T02): header of the lines that post together.

    - ``number`` — the organisation's journal number, given when the entry is posted (gap-free
      ``JournalSequence``, C-02-T05); empty for drafts; unique per organisation;
    - ``date`` — the accounting date of every line;
    - ``type`` — manual, sales, purchase, payment… (``JournalType``; modules may add types);
    - ``journal_type`` — General, Adjusting, Reclass, Tax adjustment, or a system type (Closing,
      Payroll, Depreciation) — ``JournalCategory`` (C-03-T01);
    - ``status`` — draft, awaiting approval, posted, reversed; posted and reversed entries can't
      change (C-02-T04) except Posted → Reversed;
    - ``source_type`` / ``source_id`` — the document that posted it (``sales.Invoice`` + public id);
    - ``narration`` — what the entry is for;
    - ``book_scope`` — the books its lines touch (``both`` when lines touch both books);
    - ``reversal_of`` — the entry this one reverses (a reversal has its own number);
    - ``auto_reverse_on`` — the date its reversal is posted by itself (C-03-T09);
    - ``posted_by`` / ``posted_at`` — set when posted (with ``created_by`` from ``OrgOwnedModel``).

    Lock dates (A-05-T06): posting an entry dated on or before the GL lock is refused
    (``LockedPeriod``, 409 ``lock.violation``) — checked when the entry **becomes** posted;
    drafts in a locked period may be kept and edited, and reversing a posted entry (status only;
    the reversal is a new entry, checked on its own date) is not a change in its period.
    """

    lock_module = "gl"
    lock_date_field = "date"

    number = models.PositiveBigIntegerField(_("journal number"), null=True, blank=True)
    date = models.DateField(_("date"))
    type = models.CharField(
        _("journal type"), max_length=32, choices=JournalType.choices, default=JournalType.MANUAL
    )
    journal_type = models.CharField(
        _("journal type"),
        max_length=20,
        choices=JournalCategory.choices,
        default=JournalCategory.GENERAL,
        db_default=JournalCategory.GENERAL,
    )
    status = models.CharField(
        _("status"), max_length=20, choices=JournalStatus.choices, default=JournalStatus.DRAFT
    )
    source_type = models.CharField(_("source document type"), max_length=60, blank=True)
    source_id = models.CharField(_("source document"), max_length=64, blank=True)
    narration = models.TextField(_("narration"), blank=True)
    book_scope = models.CharField(
        _("books"), max_length=16, choices=Book.choices, default=Book.BOTH
    )
    reversal_of = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reversed_by",
        verbose_name=_("reverses"),
    )
    posted_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("posted by"),
    )
    posted_at = models.DateTimeField(_("posted at"), null=True, blank=True)
    auto_reverse_on = models.DateField(
        _("reverse automatically on"),
        null=True,
        blank=True,
        help_text=_("An accrual's reversal is posted by itself on this date."),
    )

    class Meta:
        ordering = ("-date", "-number", "-pk")
        verbose_name = _("journal entry")
        verbose_name_plural = _("journal entries")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "number"),
                condition=models.Q(number__isnull=False),
                name="ledger_journal_number_unique_per_org",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=JournalStatus.values),
                name="ledger_journal_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(book_scope__in=Book.values),
                name="ledger_journal_book_scope_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(type=""), name="ledger_journal_type_required"
            ),
            models.CheckConstraint(
                condition=models.Q(journal_type__in=JournalCategory.values),
                name="ledger_journal_category_valid",
            ),
            # Posted and reversed entries have their number and posting time; drafts have neither.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status__in=sorted(LOCKED_STATUSES),
                        number__isnull=False,
                        posted_at__isnull=False,
                    )
                    | models.Q(
                        status__in=[JournalStatus.DRAFT, JournalStatus.AWAITING_APPROVAL],
                        number__isnull=True,
                    )
                ),
                name="ledger_journal_number_when_posted",
            ),
            models.CheckConstraint(
                condition=~models.Q(reversal_of=models.F("pk")),
                name="ledger_journal_not_own_reversal",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "date"), name="ledger_journal_date_idx"),
            models.Index(
                fields=("organisation", "source_type", "source_id"),
                name="ledger_journal_source_idx",
            ),
            models.Index(
                fields=("organisation", "auto_reverse_on"),
                name="ledger_journal_autorev_idx",
                condition=models.Q(auto_reverse_on__isnull=False, status="posted"),
            ),
        ]

    def __str__(self) -> str:
        if self.number:
            return str(_("Journal %(number)s") % {"number": self.number})
        return str(_("Draft journal"))

    @property
    def is_locked(self) -> bool:
        return self.status in LOCKED_STATUSES

    def _override(self) -> Any:
        return self.overrides.select_related("user").order_by("-at", "-pk").first()

    @property
    def override_reason(self) -> str:
        """F-07-T04: why it was posted past a negative-balance warning ("" when it wasn't) —
        the C-03 ``JournalOverride`` kept with the entry (the latest when several)."""
        found = self._override()
        return found.reason if found is not None else ""

    @property
    def override_by(self) -> Any:
        """F-07-T04: who posted it past the warning (``None`` when no one had to)."""
        found = self._override()
        return found.user if found is not None else None

    @property
    def is_opening(self) -> bool:
        """An opening-balance journal: the conversion's opening journal or a correction of it
        (C-05-T05, T07)."""
        return self.type == JournalType.OPENING

    def lock_applies(self, stored: dict[str, Any] | None) -> bool:
        """Lock dates apply when the entry is being posted (A-05-T06)."""
        was = stored["status"] if stored is not None else None
        return self.status == JournalStatus.POSTED and was != JournalStatus.POSTED

    # ---- append-only guard (C-02-T04) ----------------------------------------------------

    def _stored(self) -> dict[str, Any] | None:
        if self.pk is None:
            return None
        names = [field.attname for field in self._meta.concrete_fields]
        row: dict[str, Any] | None = (
            type(self)._base_manager.filter(pk=self.pk).values(*names).first()
        )
        return row

    def check_change_allowed(self) -> None:
        """Refuse any change to a posted/reversed entry except Posted → Reversed (status only)."""
        stored = self._stored()
        if stored is None or stored["status"] not in LOCKED_STATUSES:
            return
        changed = {name for name, value in stored.items() if getattr(self, name) != value} - {
            "updated_at"
        }
        if (
            stored["status"] == JournalStatus.POSTED
            and self.status == JournalStatus.REVERSED
            and changed <= _REVERSAL_CHANGES
        ):
            return
        # Even an unchanged save would rewrite the row (updated_at): refused like the database.
        raise _locked_error(self, stored["number"])

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.check_change_allowed()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        stored = self._stored()
        if stored is not None and stored["status"] in LOCKED_STATUSES:
            raise _locked_error(self, stored["number"])
        deleted: tuple[int, dict[str, int]] = super().delete(*args, **kwargs)
        return deleted


class AdjustmentDirection(models.TextChoices):
    """How a tax adjustment category usually moves net income for tax (K-07-T04)."""

    ADDITION = "addition", _("Addition to net income")
    DEDUCTION = "deduction", _("Deduction from net income")


class TaxAdjustmentCategory(models.Model):
    """A Schedule 1 line that explains a book-tax difference (platform data, K-07-T04, ADR-0008).

    Every tax-adjustment journal line on a revenue or expense account names one (amortization
    add-back, CCA deduction, 50 % meals and entertainment…); an accounting-only line may name one
    too. The Book Reconciliation report and the Schedule 1-style NI reconciliation group the
    differences by category (K-07-T11, T12). Seeded by ``numo9.ledger.tax_categories``
    (``seed_tax_categories``, data migration and after every ``migrate``); rows are referenced
    by posted lines, so a category is retired (``is_active``), never deleted.
    """

    key = models.SlugField(_("key"), max_length=40, unique=True)
    name = models.CharField(_("name"), max_length=120)
    description = models.CharField(_("description"), max_length=300, blank=True)
    schedule1_line = models.CharField(
        _("Schedule 1 line"),
        max_length=8,
        blank=True,
        help_text=_("The T2 Schedule 1 line the difference is reported on (blank: other)."),
    )
    direction = models.CharField(
        _("usual direction"), max_length=12, choices=AdjustmentDirection.choices
    )
    sort = models.PositiveSmallIntegerField(_("order"), default=0)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("sort", "key")
        verbose_name = _("tax adjustment category")
        verbose_name_plural = _("tax adjustment categories")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(direction__in=AdjustmentDirection.values),
                name="ledger_taxcategory_direction_valid",
            ),
        ]

    def __str__(self) -> str:
        return str(self.label)

    @property
    def label(self) -> Any:
        """The translated name of a seeded category (its stored name otherwise)."""
        from .tax_categories import LABELS

        found = LABELS.get(self.key)
        return found[0] if found else self.name

    @property
    def help_text(self) -> Any:
        from .tax_categories import LABELS

        found = LABELS.get(self.key)
        return found[1] if found else self.description


class JournalLine(OrgOwnedModel):
    """One debit or credit of an entry (C-02-T02).

    ``debit`` and ``credit`` are separate non-negative ``numeric(18, 2)`` columns and exactly one
    is greater than zero (database checks). ``book`` puts the line in both books or one of them.
    ``organisation`` repeats the entry's (the partition key of C-02-T03 and the RLS key); the
    primary key is ``(organisation, id)`` so the table can be hash-partitioned by organisation
    (ADR-0003 §5), ``id`` coming from the sequence ``ledger_journalline_id_seq``. Lines are written
    only by ``numo9.ledger.services`` (C-02-T08, T14) and are not audited one by one: the entry's
    posting event lists them.
    """

    pk = models.CompositePrimaryKey("organisation", "id")
    id = models.BigIntegerField(
        _("line ID"),
        editable=False,
        db_default=models.Func(models.Value("ledger_journalline_id_seq"), function="nextval"),
    )
    entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name="lines",
        verbose_name=_("journal entry"),
    )
    line_no = models.PositiveSmallIntegerField(_("line"))
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="journal_lines", verbose_name=_("account")
    )
    debit = models.DecimalField(
        _("debit"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0")
    )
    credit = models.DecimalField(
        _("credit"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0")
    )
    book = models.CharField(_("book"), max_length=16, choices=Book.choices, default=Book.BOTH)
    #: The entry's date, copied on every line (K-01-T04: report aggregation by account and date
    #: without a join). Filled by the database (trigger) from the entry when a line is inserted,
    #: and kept equal when a draft's date changes.
    date = models.DateField(_("date"), null=True, blank=True, editable=False)
    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="journal_lines",
        verbose_name=_("contact"),
    )
    tracking = models.JSONField(_("tracking"), default=dict, blank=True)
    #: The project the line is for (J-01-T03): revenue and cost by project (the project P&L).
    #: Nullable and without a default, so adding it rewrites nothing (partitioned table); its
    #: index is partial (lines with a project only).
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="journal_lines",
        db_index=False,
        verbose_name=_("project"),
    )
    description = models.CharField(_("description"), max_length=500, blank=True)
    tax_code = models.CharField(_("tax code"), max_length=60, blank=True)
    #: The Schedule 1 category a one-book line explains (K-07-T04): required on tax-adjustment
    #: lines on revenue and expense accounts, optional on accounting-only lines, never on lines
    #: of both books.
    tax_category = models.ForeignKey(
        TaxAdjustmentCategory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        verbose_name=_("tax adjustment category"),
    )

    #: Foreign currency (R-02-T01): a line of a document in another currency than the base keeps
    #: the document's amount beside the ledger amount. ``debit`` / ``credit`` stay the **base
    #: currency (CAD) amount** — the only figures the trial balance and every report add up;
    #: ``currency`` is the document's currency, ``foreign_amount`` its amount in that currency,
    #: signed like the line (debit positive, credit negative; 0 for a pure base-currency
    #: adjustment such as a revaluation of the line's account), ``exchange_rate`` the rate the
    #: conversion used (one unit of ``currency`` in the base currency). All three are empty on a
    #: base-currency line (database check: currency and foreign amount together). Nullable without
    #: a default: adding them rewrites no row of the partitioned table.
    currency = models.CharField(_("currency"), max_length=3, null=True, blank=True)  # noqa: DJ001
    foreign_amount = models.DecimalField(
        _("foreign amount"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    exchange_rate = models.DecimalField(
        _("exchange rate"), max_digits=20, decimal_places=10, null=True, blank=True
    )

    # Lines have no public id of their own (the entry's is used), no creator (the entry's) and are
    # never soft-deleted (posted lines are append-only; draft lines are replaced).
    public_id = None  # type: ignore[assignment]
    created_by = None
    deleted_at = None

    class Meta:
        ordering = ("entry_id", "line_no")
        verbose_name = _("journal line")
        verbose_name_plural = _("journal lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(debit__gte=0), name="ledger_line_debit_not_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(credit__gte=0), name="ledger_line_credit_not_negative"
            ),
            models.CheckConstraint(
                condition=(models.Q(debit__gt=0, credit=0) | models.Q(debit=0, credit__gt=0)),
                name="ledger_line_one_side",
            ),
            models.CheckConstraint(
                condition=models.Q(book__in=Book.values), name="ledger_line_book_valid"
            ),
            models.UniqueConstraint(
                fields=("organisation", "entry", "line_no"), name="ledger_line_no_unique"
            ),
            # R-02-T01: a foreign amount always says its currency, and the other way round.
            models.CheckConstraint(
                condition=(
                    models.Q(currency__isnull=True, foreign_amount__isnull=True)
                    | models.Q(currency__isnull=False, foreign_amount__isnull=False)
                ),
                name="ledger_line_foreign_currency_pair",
            ),
            models.CheckConstraint(
                condition=models.Q(exchange_rate__isnull=True) | models.Q(exchange_rate__gt=0),
                name="ledger_line_exchange_rate_positive",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # Trial balance per book (C-02-T11): one partition, one index range per account.
            models.Index(
                fields=("organisation", "account", "book"), name="ledger_line_account_book_idx"
            ),
            models.Index(fields=("organisation", "entry"), name="ledger_line_entry_idx"),
            # Report aggregation: period balances by account (K-01-T04).
            models.Index(
                fields=("organisation", "account", "date", "book"),
                name="ledger_line_account_date_idx",
            ),
            # A contact's lines (AR/AP sub-ledger views, C-03-T02).
            models.Index(
                fields=("organisation", "contact"),
                name="ledger_line_contact_idx",
                condition=models.Q(contact__isnull=False),
            ),
            # A project's lines (the project P&L and its drill-down, J-01-T05).
            models.Index(
                fields=("organisation", "project", "date"),
                name="ledger_line_project_idx",
                condition=models.Q(project__isnull=False),
            ),
        ]

    def __str__(self) -> str:
        side = f"Dr {self.debit}" if self.debit else f"Cr {self.credit}"
        return f"{self.entry_id}/{self.line_no} {side}"

    @property
    def amount(self) -> Decimal:
        """Signed amount: debit positive, credit negative."""
        return self.debit - self.credit

    @property
    def is_foreign(self) -> bool:
        """The line keeps a foreign-currency amount (R-02-T01)."""
        return bool(self.currency)

    def _entries_touched(self) -> set[int]:
        """The entry the line is in, and the one it was in before (a draft line may move)."""
        touched = {self.entry_id} if self.entry_id is not None else set()
        if not self._state.adding:
            previous = (
                type(self)
                ._base_manager.filter(organisation_id=self.organisation_id, id=self.id)
                .values_list("entry_id", flat=True)
                .first()
            )
            if previous is not None:
                touched.add(previous)
        return touched

    def _refuse_if_locked(self) -> None:
        locked = (
            JournalEntry._base_manager.filter(
                pk__in=self._entries_touched(), status__in=LOCKED_STATUSES
            )
            .values_list("number", flat=True)
            .first()
        )
        if locked is not None:
            raise _locked_error(None, locked)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.entry_id is not None and not self.organisation_id:
            self.organisation_id = self.entry.organisation_id
        self._refuse_if_locked()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        self._refuse_if_locked()
        return super().delete(*args, **kwargs)


class JournalSequence(OrgOwnedModel):
    """The organisation's journal numbers (C-02-T05, ADR-0003 §4): one row per organisation.

    ``next_number`` is taken with ``UPDATE … SET next_number = next_number + 1 … RETURNING`` inside
    the posting transaction (``numo9.ledger.sequence.allocate_journal_number``): the row lock
    serialises one organisation's postings for the few milliseconds until commit, other
    organisations never wait, and a rollback gives the number back — no gaps. ``prefix`` and
    ``padding`` only format the number for people (``JE-000042``); the entry stores the integer.
    Not audited (one update per posting); not sensitive.
    """

    next_number = models.PositiveBigIntegerField(_("next number"), default=1)
    prefix = models.CharField(_("prefix"), max_length=10, blank=True, default="JE-")
    padding = models.PositiveSmallIntegerField(_("digits"), default=6)

    class Meta:
        verbose_name = _("journal number sequence")
        verbose_name_plural = _("journal number sequences")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("organisation",), name="ledger_journalseq_one_per_org"),
            models.CheckConstraint(
                condition=models.Q(next_number__gte=1), name="ledger_journalseq_next_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(padding__lte=12), name="ledger_journalseq_padding_max"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.prefix}{str(self.next_number).zfill(self.padding)}"

    def format(self, number: int) -> str:
        return f"{self.prefix}{str(number).zfill(self.padding)}"


class JournalOverride(OrgOwnedModel):
    """An adviser's reason for posting a journal that drives a bank or cash account below zero
    (C-03-T08): the journal, who, when, why, and the shortfalls they were warned about
    (``[{account, lowest, lowest_on, message}…]``). Written by the posting service only."""

    entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name="overrides",
        verbose_name=_("journal entry"),
    )
    reason = models.TextField(_("reason"))
    user = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("by"),
    )
    at = models.DateTimeField(_("at"), default=timezone.now)
    shortfalls = models.JSONField(_("shortfalls"), default=list)

    class Meta:
        ordering = ("-at", "-pk")
        verbose_name = _("journal override")
        verbose_name_plural = _("journal overrides")

    def __str__(self) -> str:
        return f"{self.entry} · {self.reason[:40]}"


# ---- journal approval (C-04-T02) ---------------------------------------------------------------


class ApprovalDecision(models.TextChoices):
    PENDING = "pending", _("Waiting")
    APPROVED = "approved", _("Approved")
    REJECTED = "rejected", _("Rejected")
    WITHDRAWN = "withdrawn", _("Withdrawn")


class JournalApproval(OrgOwnedModel):
    """One round of approval of a manual journal (C-04-T02): submitted by someone, decided by
    someone else. A journal sent back and submitted again gets a new round; the latest one is
    the journal's approval state. ``total`` is the journal's total when submitted; ``limit`` the
    approver's effective approval limit when they approved (A-03)."""

    entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.CASCADE,
        related_name="approvals",
        verbose_name=_("journal"),
    )
    total = models.DecimalField(_("total"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    submitted_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("submitted by"),
    )
    submitted_at = models.DateTimeField(_("submitted at"), default=timezone.now)
    decision = models.CharField(
        _("decision"),
        max_length=10,
        choices=ApprovalDecision.choices,
        default=ApprovalDecision.PENDING,
    )
    decided_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("decided by"),
    )
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)
    reason = models.TextField(_("reason"), blank=True)
    limit = models.DecimalField(
        _("approval limit"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("entry", "-submitted_at", "-pk")
        verbose_name = _("journal approval")
        verbose_name_plural = _("journal approvals")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(decision__in=ApprovalDecision.values),
                name="ledger_approval_decision_valid",
            ),
            models.UniqueConstraint(
                fields=["entry"],
                condition=models.Q(decision="pending"),
                name="ledger_approval_one_pending",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.entry} · {self.get_decision_display()}"


# ---- recurring journals (C-04-T04) --------------------------------------------------------------


class RecurringMode(models.TextChoices):
    """What each occurrence of a recurring journal becomes."""

    DRAFT = "draft", _("Save as a draft")
    POST = "post", _("Post")


class RecurringJournalTemplate(AuditedModel, OrgOwnedModel):
    """A journal that repeats on a schedule (C-04-T04): the lines and header of the journal, an
    RFC 5545 recurrence rule, a start and an optional end date, and the mode — each occurrence a
    draft or posted. ``next_run`` is the next occurrence still to generate (``None``: finished);
    ``paused`` templates generate nothing; ``version`` goes up on every edit and is stored on each
    run (C-04 risk: template drift). ``lines`` is validated by ``numo9.ledger.recurring``:
    ``[{account, debit, credit, book, contact, description}]`` with public ids, balanced."""

    name = models.CharField(_("name"), max_length=200)
    narration = models.CharField(_("narration"), max_length=1000, blank=True)
    journal_type = models.CharField(
        _("journal type"),
        max_length=20,
        choices=JournalCategory.choices,
        default=JournalCategory.GENERAL,
    )
    lines = models.JSONField(_("lines"), default=list)
    rrule = models.CharField(
        _("schedule"),
        max_length=500,
        help_text=_("An RFC 5545 recurrence rule, e.g. FREQ=MONTHLY;INTERVAL=1."),
    )
    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"), null=True, blank=True)
    mode = models.CharField(
        _("mode"), max_length=10, choices=RecurringMode.choices, default=RecurringMode.DRAFT
    )
    next_run = models.DateField(_("next run"), null=True, blank=True)
    paused = models.BooleanField(_("paused"), default=False)
    version = models.PositiveIntegerField(_("version"), default=1)

    class Meta:
        ordering = ("name", "pk")
        verbose_name = _("recurring journal")
        verbose_name_plural = _("recurring journals")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "paused", "next_run"], name="ledger_recur_due"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(mode__in=RecurringMode.values),
                name="ledger_recur_mode_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F("start_date")),
                name="ledger_recur_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        from .recurring import validate_template

        validate_template(self)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self._state.adding and self.next_run is None:
            from .recurring import first_run

            self.next_run = first_run(self)
        super().save(*args, **kwargs)


class RecurringRunStatus(models.TextChoices):
    CREATED = "created", _("Created")
    SKIPPED = "skipped", _("Skipped")


class RecurringJournalRun(OrgOwnedModel):
    """One occurrence of a recurring journal (C-04-T06). **Unique per (template, date)**: the
    idempotency row — a tick that runs twice (two workers, a restart) inserts it once, and only
    the insert that wins creates the journal. A skipped occurrence (its date locked or closed, or
    the journal refused) is recorded with the reason, never posted on another date."""

    template = models.ForeignKey(
        RecurringJournalTemplate,
        on_delete=models.CASCADE,
        related_name="runs",
        verbose_name=_("recurring journal"),
    )
    occurrence_date = models.DateField(_("occurrence date"))
    template_version = models.PositiveIntegerField(_("template version"))
    status = models.CharField(_("status"), max_length=10, choices=RecurringRunStatus.choices)
    entry = models.OneToOneField(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="recurring_run",
        verbose_name=_("journal"),
    )
    code = models.CharField(_("reason code"), max_length=100, blank=True)
    message = models.TextField(_("reason"), blank=True)

    class Meta:
        ordering = ("template", "-occurrence_date")
        verbose_name = _("recurring journal run")
        verbose_name_plural = _("recurring journal runs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["template", "occurrence_date"], name="ledger_recur_run_once"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=RecurringRunStatus.values),
                name="ledger_recur_run_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.template} · {self.occurrence_date}"


# ---- period close and year-end (C-06) ----------------------------------------------------------


class CloseKind(models.TextChoices):
    MONTH = "month", _("Period close")
    YEAR_END = "year_end", _("Year-end close")


class PeriodClose(OrgOwnedModel):
    """One close of one module up to ``period_end`` (C-06-T01).

    - ``module`` — the lock module closed (``gl``, ``ar``, ``ap``, ``bank``, ``payroll``,
      ``tax``); closing sets its lock date to ``period_end`` (C-06-T02);
    - ``kind`` — a month close, or the **year-end** close of the general ledger: its closing
      journals (one per book: ``accounting_entry``, ``tax_entry``, C-06-T04) move the year's
      profit or loss to retained earnings;
    - ``closed_by`` / ``closed_at``; ``reopened_by`` / ``reopened_at`` and ``reason`` once
      reopened (C-06-T05; the row stays, as history);
    - ``previous_lock`` — the module's lock dates before the close (``{"everyone": …,
      "advisers_only": …}``), restored when it is reopened.

    At most one **open** (not reopened) close per organisation, module and period end; at most
    one open year-end close per organisation and fiscal year end (no double closing journal).
    """

    module = models.CharField(_("module"), max_length=16)
    period_end = models.DateField(_("period end"))
    kind = models.CharField(
        _("kind"), max_length=10, choices=CloseKind.choices, default=CloseKind.MONTH
    )
    closed_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="+", verbose_name=_("closed by")
    )
    closed_at = models.DateTimeField(_("closed at"), default=timezone.now)
    reopened_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reopened by"),
    )
    reopened_at = models.DateTimeField(_("reopened at"), null=True, blank=True)
    reason = models.TextField(_("reason for reopening"), blank=True)
    previous_lock = models.JSONField(_("lock dates before the close"), default=dict, blank=True)
    accounting_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("closing journal, accounting book"),
    )
    tax_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("closing journal, tax book"),
    )

    class Meta:
        ordering = ("module", "period_end", "closed_at")
        verbose_name = _("period close")
        verbose_name_plural = _("period closes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=CloseKind.values), name="ledger_close_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(module__in=["gl", "ar", "ap", "bank", "payroll", "tax"]),
                name="ledger_close_module_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(kind=CloseKind.YEAR_END) | models.Q(module="gl"),
                name="ledger_close_year_end_gl",
            ),
            models.CheckConstraint(
                condition=models.Q(reopened_at__isnull=True)
                | (models.Q(reopened_by__isnull=False) & ~models.Q(reason="")),
                name="ledger_close_reopen_reasoned",
            ),
            models.UniqueConstraint(
                fields=("organisation", "module", "period_end"),
                condition=models.Q(reopened_at__isnull=True),
                name="ledger_close_one_open",
            ),
            models.UniqueConstraint(
                fields=("organisation", "period_end"),
                condition=models.Q(reopened_at__isnull=True, kind="year_end"),
                name="ledger_close_one_year_end",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "module", "period_end"), name="ledger_close_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.module} {self.period_end:%Y-%m-%d}"

    @property
    def is_open(self) -> bool:
        """Still closed (not reopened)."""
        return self.reopened_at is None


class RecodeStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    RUNNING = "running", _("Running")
    COMPLETED = "completed", _("Completed")
    FAILED = "failed", _("Failed")
    UNDONE = "undone", _("Undone")


class RecodeBatch(AuditedModel, OrgOwnedModel):
    """One find-and-recode (C-07-T01): the search (``criteria`` — ``{"match": "all"|"any",
    "conditions": [{field, op, value}]}``, C-07-T02), the new coding (``changes`` — any of
    ``account``, ``tax_code``, ``tracking``, ``contact``; amounts never change), the counts
    (``line_count`` recoded, ``excluded_count`` left out with a reason, C-07-T03) and the
    progress of the run. Executing reverses and re-posts each affected entry (append-only,
    C-07-T05); **undo** reverses those re-posts, latest batch first (C-07-T07) — ``undone_by`` /
    ``undone_at`` / ``undo_reason``."""

    name = models.CharField(_("name"), max_length=200, blank=True)
    criteria = models.JSONField(_("search"), default=dict)
    changes = models.JSONField(_("new coding"), default=dict)
    status = models.CharField(
        _("status"), max_length=10, choices=RecodeStatus.choices, default=RecodeStatus.DRAFT
    )
    line_count = models.PositiveIntegerField(_("lines recoded"), default=0)
    excluded_count = models.PositiveIntegerField(_("lines excluded"), default=0)
    progress = models.PositiveIntegerField(_("lines done"), default=0)
    error = models.TextField(_("error"), blank=True)
    executed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("run by"),
    )
    executed_at = models.DateTimeField(_("run at"), null=True, blank=True)
    undone_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("undone by"),
    )
    undone_at = models.DateTimeField(_("undone at"), null=True, blank=True)
    undo_reason = models.TextField(_("reason for undoing"), blank=True)
    #: The lines chosen in the preview (C-07-T05/T06): ``[{"entry", "line_no", "fingerprint"}]``
    #: — ``None`` recodes every line the search finds when the batch runs.
    selection = models.JSONField(_("chosen lines"), null=True, blank=True)
    #: Entries that could not be recoded when the batch ran — a line changed since the preview
    #: (``conflict``, C-07-T06) or a posting refused — ``[{"entry", "number", "lines", "code",
    #: "message"}]``; their lines keep their coding.
    problems = models.JSONField(
        _("problems"), default=list, blank=True, db_default=models.Value([], models.JSONField())
    )
    job_run = models.ForeignKey(
        "jobs.JobRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("background job"),
    )

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("recode batch")
        verbose_name_plural = _("recode batches")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=RecodeStatus.values),
                name="ledger_recode_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=RecodeStatus.UNDONE)
                | (models.Q(undone_by__isnull=False) & models.Q(undone_at__isnull=False)),
                name="ledger_recode_undone_recorded",
            ),
            models.CheckConstraint(
                condition=models.Q(progress__lte=models.F("line_count"))
                | models.Q(status=RecodeStatus.DRAFT),
                name="ledger_recode_progress_max",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="ledger_recode_status_idx"),
        ]

    def __str__(self) -> str:
        return self.name or f"Recode {self.public_id}"


class RecodeLineChange(OrgOwnedModel):
    """One journal line a batch recoded: the line (``entry`` + ``line_no``; ``line_id`` its id
    then), its coding ``before`` and ``after`` (``{account, tax_code, tracking, contact}`` with
    public ids) and the amounts it carried (unchanged), ``fingerprint`` — the line as previewed,
    compared again at execute (C-07-T06) — and the entries of the change: the reversal of the
    original and the re-post with the new coding."""

    batch = models.ForeignKey(
        RecodeBatch, on_delete=models.CASCADE, related_name="lines", verbose_name=_("batch")
    )
    entry = models.ForeignKey(
        JournalEntry, on_delete=models.PROTECT, related_name="+", verbose_name=_("journal entry")
    )
    line_no = models.PositiveSmallIntegerField(_("line"))
    line_id = models.BigIntegerField(_("line ID"))
    before = models.JSONField(_("before"), default=dict)
    after = models.JSONField(_("after"), default=dict)
    debit = models.DecimalField(
        _("debit"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0")
    )
    credit = models.DecimalField(
        _("credit"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0")
    )
    fingerprint = models.CharField(_("fingerprint"), max_length=64, blank=True)
    reversal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal"),
    )
    repost_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("re-post"),
    )
    #: Undo (C-07-T07): the reversal of the re-post and the entry posted again with the coding
    #: ``before``.
    undo_reversal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("undo reversal"),
    )
    undo_repost_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("restored entry"),
    )

    class Meta:
        ordering = ("batch_id", "entry_id", "line_no")
        verbose_name = _("recoded line")
        verbose_name_plural = _("recoded lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("batch", "entry", "line_no"), name="ledger_recode_line_once"
            ),
            models.CheckConstraint(
                condition=models.Q(debit__gte=0) & models.Q(credit__gte=0),
                name="ledger_recode_line_amounts",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "entry"), name="ledger_recode_entry_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.entry_id}/{self.line_no}"

"""Loan account provisioning (FN-01-T06): a loan gets its ledger accounts without CoA setup.

``LoanAccountProvisioner(loan)`` looks for the accounts a loan needs and proposes the missing ones
(ADR-0010 §6, wireframe FN-01.5):

- **loan** — the loan's own liability (borrowed) or receivable (lent) **sub-account**, named after
  the loan ("Vehicle loan — RBC Royal Bank"), under the **parent** for its kind:

  =========================  ===========================  ==========  =====================
  kind                       parent (found by GIFI, else   sub-type    GIFI of the loan
                             proposed)                                 account
  =========================  ===========================  ==========  =====================
  borrowed, term-type        3140 (then 3143, 3144…;       non-current 3140 Long-term debt
                             never 3141), else *2690
                             Loans*
  borrowed, mortgage         3141, then as term-type       non-current 3141 Mortgages
  borrowed, line of credit   2701, else *2460 Lines of     current     2701 Loans from
                             credit*                                   Canadian banks
  borrowed, shareholder      2780–2783, else *2610         current     2780 Due to
                             Shareholder loans*                        shareholder(s)
  lent, shareholder          1300–1303, else *1350 Loans   current     1300 Due from
                             to shareholders*              asset       shareholder(s)
  lent, other                2360–2363, else *1850 Loans   non-current 2360 Long-term loans
                             receivable*                   asset
  =========================  ===========================  ==========  =====================

  A parent must be able to take sub-accounts (C-01 post-to-leaf rule): active, not a system or
  bank account, without postings of its own. When the chart's account (the template's 2700 Bank
  loan, 2600 Due to shareholder…) can't, a new parent is proposed instead;
- **interest** — interest expense (borrowed: an expense account with GIFI 8710, else *6050
  Interest expense*) or income (lent: GIFI 8090–8103, else *4500 Interest income*, GIFI 8094);
- **accrued interest** — a liability with GIFI 2629 (else *2630 Accrued interest payable*) or an
  asset with GIFI 1067 (else *1250 Accrued interest receivable*).

Accounts already linked on the loan are kept as they are (a person chose them). Interest and
accrued-interest accounts are shared by every loan; the loan account is one per loan.

``preview()`` changes nothing and returns the proposals (the editor's card); ``apply(actor=…)``
creates the missing accounts and links all of them to the loan in one transaction, audited as
``finance.loan.accounts_provisioned``. A proposed code already taken moves to the next free
number.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import Loan, LoanType

PARENT = "parent"
LOAN = "loan"
INTEREST = "interest"
ACCRUED = "accrued_interest"

#: Loan field each role is linked to.
FIELDS: dict[str, str] = {
    LOAN: "loan_account",
    INTEREST: "interest_account",
    ACCRUED: "accrued_interest_account",
}


@dataclass(frozen=True)
class Spec:
    """Where an account of a role lives: GIFI codes that identify it, and what to create."""

    gifi_codes: tuple[str, ...]
    subtypes: tuple[str, ...]
    code: str
    name: str
    gifi: str
    subtype: str


@dataclass(frozen=True)
class Proposal:
    """One account of the loan: used as it is, or to be created."""

    role: str
    action: str  # "existing" or "create"
    code: str
    name: str
    gifi: str
    subtype: str
    parent_code: str = ""
    account: Any = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "action": self.action,
            "code": self.code,
            "name": self.name,
            "gifi": self.gifi,
            "subtype": self.subtype,
            "parent_code": self.parent_code,
            "account": str(self.account.public_id) if self.account is not None else None,
        }


def _range(first: int, last: int) -> tuple[str, ...]:
    return tuple(str(n) for n in range(first, last + 1))


def _kind(loan: Loan) -> str:
    if not loan.is_borrowed:
        return "lent_shareholder" if loan.is_shareholder_loan else "lent"
    if loan.is_shareholder_loan:
        return "shareholder"
    if loan.type == LoanType.LINE_OF_CREDIT:
        return "line_of_credit"
    if loan.type == LoanType.MORTGAGE:
        return "mortgage"
    return "term"


#: Long-term debt GIFI codes other than mortgages, the general one first.
TERM_DEBT = ("3140", "3143", "3144", "3147", "3145", "3146", "3142", "3148")


#: (parent spec, GIFI of the loan's own account) per kind.
PARENTS: dict[str, tuple[Spec, str]] = {
    "term": (
        Spec(
            TERM_DEBT, ("non_current_liability",), "2690", "Loans", "3140", "non_current_liability"
        ),
        "3140",
    ),
    "mortgage": (
        Spec(
            ("3141", *TERM_DEBT),
            ("non_current_liability",),
            "2690",
            "Loans",
            "3140",
            "non_current_liability",
        ),
        "3141",
    ),
    "line_of_credit": (
        Spec(
            ("2701",),
            ("current_liability",),
            "2460",
            "Lines of credit",
            "2701",
            "current_liability",
        ),
        "2701",
    ),
    "shareholder": (
        Spec(
            _range(2780, 2783),
            ("current_liability",),
            "2610",
            "Shareholder loans",
            "2780",
            "current_liability",
        ),
        "2780",
    ),
    "lent_shareholder": (
        Spec(
            _range(1300, 1303),
            ("current_asset",),
            "1350",
            "Loans to shareholders",
            "1300",
            "current_asset",
        ),
        "1300",
    ),
    "lent": (
        Spec(
            _range(2360, 2363),
            ("non_current_asset",),
            "1850",
            "Loans receivable",
            "2360",
            "non_current_asset",
        ),
        "2360",
    ),
}

INTEREST_EXPENSE = Spec(
    _range(8710, 8714),
    ("operating_expense", "other_expense"),
    "6050",
    "Interest expense",
    "8710",
    "operating_expense",
)
INTEREST_INCOME = Spec(
    _range(8090, 8103),
    ("other_income", "revenue"),
    "4500",
    "Interest income",
    "8094",
    "other_income",
)
ACCRUED_PAYABLE = Spec(
    ("2629",),
    ("current_liability",),
    "2630",
    "Accrued interest payable",
    "2629",
    "current_liability",
)
ACCRUED_RECEIVABLE = Spec(
    ("1067",),
    ("current_asset",),
    "1250",
    "Accrued interest receivable",
    "1067",
    "current_asset",
)

#: Display names of the proposed accounts (translated on the way out).
NAMES: dict[str, Any] = {
    "Loans": lambda: _("Loans"),
    "Lines of credit": lambda: _("Lines of credit"),
    "Shareholder loans": lambda: _("Shareholder loans"),
    "Loans to shareholders": lambda: _("Loans to shareholders"),
    "Loans receivable": lambda: _("Loans receivable"),
    "Interest expense": lambda: _("Interest expense"),
    "Interest income": lambda: _("Interest income"),
    "Accrued interest payable": lambda: _("Accrued interest payable"),
    "Accrued interest receivable": lambda: _("Accrued interest receivable"),
}


def _name(english: str) -> str:
    return str(NAMES[english]())


class LoanAccountProvisioner:
    """Preview → confirm for one loan's accounts (module docstring)."""

    def __init__(self, loan: Loan) -> None:
        self.loan = loan
        self.organisation = loan.organisation

    # ---- lookups ---------------------------------------------------------------------------

    def _accounts(self) -> Any:
        from numo9.ledger.models import Account, AccountStatus

        return Account._base_manager.filter(
            organisation_id=self.organisation.pk,
            deleted_at__isnull=True,
            status=AccountStatus.ACTIVE,
        ).order_by("code")

    def _candidates(self, spec: Spec) -> Iterable[Any]:
        """Active, non-system accounts of the spec's sub-types, in the spec's GIFI order (the
        first GIFI code is the preferred one), then by code."""
        rows = list(
            self._accounts().filter(
                gifi_id__in=spec.gifi_codes, subtype__in=spec.subtypes, system_role=""
            )
        )
        return sorted(rows, key=lambda a: (spec.gifi_codes.index(a.gifi_id), a.code))

    def _find(self, spec: Spec, *, leaf: bool) -> Any:
        from numo9.ledger.tree import is_leaf

        for account in self._candidates(spec):
            if account.is_bank:
                continue
            if leaf and not is_leaf(account):
                continue
            return account
        return None

    def _find_parent(self, spec: Spec) -> Any:
        from numo9.ledger.postings import has_postings
        from numo9.ledger.tree import MAX_DEPTH, depth

        for account in self._candidates(spec):
            if account.is_bank or has_postings(account) or depth(account) >= MAX_DEPTH:
                continue
            return account
        return None

    def _taken(self) -> set[str]:
        from numo9.ledger.models import Account

        return {
            code.lower()
            for code in Account._base_manager.filter(
                organisation_id=self.organisation.pk
            ).values_list("code", flat=True)
        }

    @staticmethod
    def _free(code: str, taken: set[str]) -> str:
        while code.lower() in taken:
            code = str(int(code) + 1).zfill(len(code))
        taken.add(code.lower())
        return code

    # ---- preview ---------------------------------------------------------------------------

    def preview(self) -> list[Proposal]:
        """Every account the loan will use, without changing anything."""
        loan = self.loan
        with org_context(self.organisation):
            taken = self._taken()
            proposals: list[Proposal] = []
            if loan.loan_account_id is not None:
                proposals.append(self._existing(LOAN, loan.loan_account))
            else:
                parent_spec, gifi = PARENTS[_kind(loan)]
                parent = self._find_parent(parent_spec)
                if parent is None:
                    code = self._free(parent_spec.code, taken)
                    proposals.append(
                        Proposal(
                            role=PARENT,
                            action="create",
                            code=code,
                            name=_name(parent_spec.name),
                            gifi=parent_spec.gifi,
                            subtype=parent_spec.subtype,
                        )
                    )
                    parent_code = code
                else:
                    parent_code = parent.code
                proposals.append(
                    Proposal(
                        role=LOAN,
                        action="create",
                        code=self._child_code(parent_code, taken),
                        name=self.loan_account_name(),
                        gifi=gifi,
                        subtype=parent_spec.subtype,
                        parent_code=parent_code,
                    )
                )
            for role, borrowed_spec, lent_spec in (
                (INTEREST, INTEREST_EXPENSE, INTEREST_INCOME),
                (ACCRUED, ACCRUED_PAYABLE, ACCRUED_RECEIVABLE),
            ):
                field = FIELDS[role]
                if getattr(loan, f"{field}_id") is not None:
                    proposals.append(self._existing(role, getattr(loan, field)))
                    continue
                spec = borrowed_spec if loan.is_borrowed else lent_spec
                found = self._find(spec, leaf=True)
                if found is not None:
                    proposals.append(self._existing(role, found))
                else:
                    proposals.append(
                        Proposal(
                            role=role,
                            action="create",
                            code=self._free(spec.code, taken),
                            name=_name(spec.name),
                            gifi=spec.gifi,
                            subtype=spec.subtype,
                        )
                    )
            return proposals

    def _child_code(self, parent_code: str, taken: set[str]) -> str:
        if parent_code.isdigit():
            return self._free(str(int(parent_code) + 1).zfill(len(parent_code)), taken)
        return self._free("2690", taken)

    def loan_account_name(self) -> str:
        label = self.loan.label
        reference = self.loan.reference.strip()
        if not self.loan.name and self.loan.contact_id is None and reference:
            return f"{label} — {reference}"
        return label

    @staticmethod
    def _existing(role: str, account: Any) -> Proposal:
        parent = account.parent
        return Proposal(
            role=role,
            action="existing",
            code=account.code,
            name=account.name_in("en-ca"),
            gifi=account.gifi_id or "",
            subtype=account.subtype,
            parent_code=parent.code if parent is not None else "",
            account=account,
        )

    def needs_confirmation(self) -> bool:
        return any(p.action == "create" for p in self.preview())

    # ---- apply -----------------------------------------------------------------------------

    def apply(self, *, actor: Any = None) -> dict[str, Any]:
        """Create the missing accounts, link them to the loan (audited) and return
        ``{"loan": …, "interest": …, "accrued_interest": …}``."""
        from numo9.audit.service import record
        from numo9.ledger.models import Account
        from numo9.ledger.renumber import acting_as

        loan = self.loan
        by = actor if getattr(actor, "is_authenticated", False) else None
        with org_context(self.organisation), acting_as(actor), transaction.atomic():
            proposals = self.preview()
            created: list[Proposal] = []
            parents: dict[str, Any] = {}
            accounts: dict[str, Any] = {}
            for proposal in proposals:
                if proposal.action == "existing":
                    accounts[proposal.role] = proposal.account
                    continue
                parent = None
                if proposal.parent_code:
                    parent = parents.get(proposal.parent_code) or Account._base_manager.get(
                        organisation_id=self.organisation.pk, code=proposal.parent_code
                    )
                account = Account(
                    organisation=self.organisation,
                    code=proposal.code,
                    name_i18n={"en-ca": proposal.name},
                    subtype=proposal.subtype,
                    gifi_id=proposal.gifi,
                    parent=parent,
                    created_by=by,
                )
                account.save()
                if proposal.role == PARENT:
                    parents[account.code] = account
                else:
                    accounts[proposal.role] = account
                created.append(proposal)
            changed = []
            for role, field in FIELDS.items():
                if getattr(loan, f"{field}_id") != accounts[role].pk:
                    setattr(loan, field, accounts[role])
                    changed.append(field)
            if changed:
                loan.save(update_fields=[*changed, "updated_at"])
            if created:
                record(
                    "finance.loan.accounts_provisioned",
                    obj=loan,
                    meta={
                        "created": [
                            {"role": p.role, "code": p.code, "name": p.name, "gifi": p.gifi}
                            for p in created
                        ]
                    },
                    actor=actor,
                )
            return accounts


def preview(loan: Loan) -> list[Proposal]:
    return LoanAccountProvisioner(loan).preview()


def as_dicts(proposals: Iterable[Proposal]) -> list[dict[str, Any]]:
    return [p.as_dict() for p in proposals]

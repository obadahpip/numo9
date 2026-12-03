"""Permissions of the Finance module: the loan register (FN-01-T11) and credit terms (FN-04-T11)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

LOANS_VIEW = register(
    Permission(
        "finance.loans.view",
        _("See loans, their terms, accounts, balances and events"),
        "finance",
        Risk.LOW,
    )
)

LOANS_MANAGE = register(
    Permission(
        "finance.loans.manage",
        _(
            "Add and edit loans, create their accounts, record disbursements, draws, repayments, "
            "rate changes and fees, and change their status"
        ),
        "finance",
        Risk.MEDIUM,
    )
)

# ---- credit terms (FN-04) ------------------------------------------------------------------

CREDIT_TERMS_VIEW = register(
    Permission(
        "finance.credit_terms.view",
        _(
            "See credit-terms interest and discounts: the interest run preview, supplier interest, "
            "discount analytics and the credit-terms accounts"
        ),
        "finance",
        Risk.LOW,
    )
)

CREDIT_TERMS_MANAGE = register(
    Permission(
        "finance.credit_terms.manage",
        _(
            "Run late interest, record supplier interest and change the credit-terms accounts "
            "(they post journals)"
        ),
        "finance",
        Risk.MEDIUM,
    )
)

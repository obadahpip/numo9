from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the budgets' audit history (K-04).
BUDGET_AUDIT_TYPES = ("budgets.Budget",)


class BudgetsConfig(AppConfig):
    """Budgets (K-04): budgets by account and project per month, per book, with the Budget vs
    actual report (K-01 engine) and the remaining budget of the E-01 commitment report."""

    name = "numo9.budgets"
    label = "budgets"
    verbose_name = _("Budgets")

    def ready(self) -> None:
        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # The budgets' history in the audit viewer: ``?scope=budgets``.
        register_scope("budgets", BUDGET_AUDIT_TYPES)
        SWEEP_FACTORIES["budgets.Budget"] = _sweep_budget

        # The remaining budget of the E-01 commitment report (K-04-T08).
        from numo9.purchases.commitments import BUDGET_FEEDS

        from .feed import remaining_budget

        if remaining_budget not in BUDGET_FEEDS:
            BUDGET_FEEDS.append(remaining_budget)

        # The Budget vs actual report in the K-01 engine (K-04-T07).
        from . import report  # noqa: F401 — registers it


def _sweep_budget(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Budget

    with org_context(organisation):
        budget = Budget(
            organisation=organisation, name=f"Sweep {uuid.uuid4().hex[:8]}", fiscal_year=2026
        )
        budget.save()
        return budget

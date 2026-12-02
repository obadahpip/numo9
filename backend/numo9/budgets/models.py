"""Budgets (K-04).

Why a ``budgets`` app: a budget is planning data of its own — it is read by the report engine
(K-01, the Budget vs actual report), by purchases (the E-01 commitment report's remaining budget)
and it reads the ledger (actuals) and projects (the dimension). Putting it in ``reports`` (report
infrastructure: layouts, notes, favourites) or ``ledger`` (the posting engine, ADR-0003) would mix
planning data into either; the codebase keeps one app per business area (projects, timesheets,
assets, finance), so budgets follow that convention.

``Budget`` (K-04-T02) — a set of planned amounts for one fiscal year of the organisation:

- ``name`` — unique in the organisation with case ignored among live budgets;
- ``fiscal_year`` — the fiscal year, numbered by the calendar year it **ends** in (year end
  31 March: FY2026 runs 1 April 2025 … 31 March 2026). ``start_date`` / ``end_date`` are the
  year's dates when the budget was made (``numo9.orgsettings.fiscal``), kept on the budget so a
  later change of year end never moves its months;
- ``version`` — Original or Revised (``BudgetVersion``): several budgets per year;
- ``book`` — the book its actuals come from: Accounting (default) or Tax (K-07, ADR-0008);
- ``status`` — Draft (editable), Approved (read-only; the report's default and the commitment
  report's budget) or Archived (history). At most one approved budget per fiscal year, book and
  version (database rule) — the one the commitment report reads is never ambiguous.

``BudgetLine`` — one amount: ``account`` (a revenue or expense account), ``project`` (the tracking
dimension, J-01; empty = the whole account), ``period`` (the first day of a month of the budget's
year) and ``amount`` (2 decimals, the account's natural sign: revenue and expenses positive, a
negative amount is a planned reversal). **Unique (budget, account, project, period)** — an empty
project counts as one value (``NULLS NOT DISTINCT``). A zero cell is no line (the grid service
removes it). Lines change only while the budget is a draft.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

MONEY_DIGITS = 18
MONEY_PLACES = 2
#: Accounts a budget line may plan (the income statement).
BUDGET_ACCOUNT_TYPES = ("revenue", "expense")


class BudgetError(ValidationError):
    """A refused change to a budget: ``{field: [error]}``, each with a stable ``budgets.…`` code."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> BudgetError:
        return cls({field: ValidationError(message, code=code, params=params or None)})


class BudgetVersion(models.TextChoices):
    ORIGINAL = "original", _("Original")
    REVISED = "revised", _("Revised")


class BudgetStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    APPROVED = "approved", _("Approved")
    ARCHIVED = "archived", _("Archived")


class BudgetBook(models.TextChoices):
    ACCOUNTING = "accounting", _("Accounting book")
    TAX = "tax", _("Tax book")


def month_starts(start: dt.date, end: dt.date) -> list[dt.date]:
    """The first day of every month from ``start``'s month to ``end``'s (12 for a year)."""
    months, day = [], start.replace(day=1)
    while day <= end:
        months.append(day)
        day = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return months


def fiscal_dates(organisation: Any, fiscal_year: int) -> tuple[dt.date, dt.date]:
    """``(start, end)`` of fiscal year ``fiscal_year`` (the year it ends in)."""
    from numo9.orgsettings.fiscal import fiscal_year as year_of
    from numo9.orgsettings.service import get_settings

    settings = get_settings(organisation)
    # The year end in calendar year ``fiscal_year`` is in the fiscal year containing it.
    probe = dt.date(fiscal_year, int(settings.fye_month), 1)
    return year_of(settings, probe)


class Budget(AuditedModel, OrgOwnedModel):
    """A budget of the organisation (module docstring)."""

    name = models.CharField(_("name"), max_length=200)
    fiscal_year = models.PositiveSmallIntegerField(_("fiscal year"))
    version = models.CharField(
        _("version"), max_length=10, choices=BudgetVersion.choices, default=BudgetVersion.ORIGINAL
    )
    book = models.CharField(
        _("book"), max_length=10, choices=BudgetBook.choices, default=BudgetBook.ACCOUNTING
    )
    status = models.CharField(
        _("status"), max_length=10, choices=BudgetStatus.choices, default=BudgetStatus.DRAFT
    )
    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"))
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        ordering = ("-fiscal_year", "name")
        verbose_name = _("budget")
        verbose_name_plural = _("budgets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="budgets_budget_name_unique",
            ),
            models.UniqueConstraint(
                fields=("organisation", "fiscal_year", "book", "version"),
                condition=models.Q(status="approved", deleted_at__isnull=True),
                name="budgets_budget_one_approved",
            ),
            models.CheckConstraint(
                condition=models.Q(version__in=BudgetVersion.values),
                name="budgets_budget_version_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=BudgetStatus.values),
                name="budgets_budget_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(book__in=BudgetBook.values), name="budgets_budget_book_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="budgets_budget_dates_order",
            ),
            models.CheckConstraint(
                condition=models.Q(fiscal_year__gte=1900, fiscal_year__lte=2999),
                name="budgets_budget_fiscal_year_range",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def months(self) -> list[dt.date]:
        return month_starts(self.start_date, self.end_date)

    @property
    def editable(self) -> bool:
        return self.status == BudgetStatus.DRAFT and self.deleted_at is None

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.name = (self.name or "").strip()
        if not self.name:
            raise BudgetError.on("name", _("Give the budget a name."), "budgets.budget.name")
        if not self.start_date or not self.end_date:
            self.start_date, self.end_date = fiscal_dates(self.organisation, int(self.fiscal_year))
        self._check_unique()
        super().save(*args, **kwargs)

    def _check_unique(self) -> None:
        live = Budget._base_manager.filter(
            organisation_id=self.organisation_id, deleted_at__isnull=True
        ).exclude(pk=self.pk)
        if live.filter(name__iexact=self.name).exists():
            raise BudgetError.on(
                "name",
                _("The name %(name)s is already used by another budget."),
                "budgets.budget.name_taken",
                name=self.name,
            )
        if self.status == BudgetStatus.APPROVED:
            other = live.filter(
                status=BudgetStatus.APPROVED,
                fiscal_year=self.fiscal_year,
                book=self.book,
                version=self.version,
            ).first()
            if other is not None:
                raise BudgetError.on(
                    "status",
                    _(
                        "%(other)s is already the approved %(version)s budget of FY%(year)s. "
                        "Archive it or set it back to draft first."
                    ),
                    "budgets.budget.approved_taken",
                    other=other.name,
                    version=str(BudgetVersion(self.version).label).lower(),
                    year=self.fiscal_year,
                )


class BudgetLine(OrgOwnedModel):
    """One planned amount (module docstring)."""

    budget = models.ForeignKey(
        Budget, on_delete=models.CASCADE, related_name="lines", verbose_name=_("budget")
    )
    account = models.ForeignKey(
        "ledger.Account", on_delete=models.PROTECT, related_name="+", verbose_name=_("account")
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("project"),
    )
    period = models.DateField(_("month"))
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)

    class Meta:
        ordering = ("budget", "account__code", "project_id", "period")
        verbose_name = _("budget line")
        verbose_name_plural = _("budget lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("budget", "account", "project", "period"),
                nulls_distinct=False,
                name="budgets_line_unique_cell",
            ),
            models.CheckConstraint(
                condition=models.Q(period__day=1), name="budgets_line_period_month_start"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "account", "period"), name="budgets_line_acct_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.budget_id} {self.account_id} {self.period:%Y-%m} {self.amount}"

    def check_rules(self, budget: Budget | None = None) -> None:
        """The line's own rules (the grid service checks them for every cell it writes)."""
        budget = budget or self.budget
        if not budget.editable:
            raise BudgetError.on(
                "budget",
                _("%(budget)s is %(status)s, so its amounts can't change. Set it back to draft."),
                "budgets.budget.locked",
                budget=budget.name,
                status=str(BudgetStatus(budget.status).label).lower(),
            )
        if self.period not in budget.months:
            raise BudgetError.on(
                "period",
                _("%(month)s isn't a month of FY%(year)s."),
                "budgets.line.period",
                month=self.period.strftime("%Y-%m"),
                year=budget.fiscal_year,
            )
        if self.account.type not in BUDGET_ACCOUNT_TYPES:
            raise BudgetError.on(
                "account",
                _(
                    "%(account)s isn't a revenue or expense account; budgets plan the "
                    "income statement."
                ),
                "budgets.line.account_type",
                account=self.account.code,
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.check_rules()
        super().save(*args, **kwargs)

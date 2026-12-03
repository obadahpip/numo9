"""Disposals (I-05): the sale, scrap, trade-in or loss of a fixed asset in both books.

**Catch-up amortization** (I-05-T03) — before anything leaves the books the asset is amortized to
the disposal date (the card's rule "catch-up depreciation to disposal date posted first"):
``catch_up(organisation, asset, disposal_date)`` continues from where the depreciation runs left
the asset (``runs.positions``: after its last posted run line, else from the register start or its
first month) through the I-02 calculators (``runs.asset_line`` → ``book.schedule``: the same
monthly periods inside the fiscal years, the same declining-balance year basis), with the asset's
``disposal_date`` set so its **last month** follows the convention (``book.stop_month``): full
month — the disposal month is amortized in full (disposed 20 Nov → November counts); half month —
disposed on the 1st…15th the month isn't amortized, after the 15th it is. So the catch-up is, to
the cent, what the runs would have charged for those months — "charge to date = schedule" — and a
disposal before any run charges every month since the asset's first month.

A posted run that already charged the asset for a month **after** its last month (a disposal dated
before months that are posted) is refused naming the run (``assets.disposal.after_run``): the run
is rolled back first (I-02-T08), then the disposal takes its place.

**Book gain or loss and the journal** (I-05-T04) — ``book_figures(…)`` (pure): of the cost still
carried (``cost_before``) and the accumulated amortization at the disposal date (catch-up
included, ``accum_before``) the disposal removes the share ``cost_pct`` — all of it at 100 %, else
``cost × pct / 100`` and ``accumulated × pct / 100`` half-up to the cent (a partial disposal is a
share of the **remaining** cost; the residual value shrinks by the same share). NBV removed = cost
removed − accumulated removed; gain (or loss, negative) = proceeds − NBV. An asset with zero NBV
sold for nothing has neither.

``journal_spec(…)`` builds the **one** journal of the disposal (journal type ``asset_disposal``,
dated the disposal date, source ``assets.disposal``) — balanced in each book (K-07):

=================================================  ===========  =========================
line                                                book         amount
=================================================  ===========  =========================
Dr amortization expense / Cr accumulated amort.    accounting   the catch-up (first)
Dr accumulated amortization                         accounting   accumulated removed
Dr asset disposal proceeds clearing                 both         proceeds
Cr the type's cost account                          both         cost removed
Cr (gain) / Dr (loss) on disposal                   accounting   proceeds − NBV
Dr accumulated CCA (tax book)                       tax          capital cost − disposition
Cr gain on disposal (capital gain)                  tax          proceeds − capital cost
=================================================  ===========  =========================

Cost and proceeds are the same fact in both books (the cost came in on a bill in both). In the
accounting book the accumulated amortization and the gain or loss close the asset; in the tax book
the asset's UCC leaves the class at the disposition — the lesser of the proceeds and the capital
cost (``tax_figures``, I-05-T05) — so accumulated CCA takes the rest of the cost, and proceeds above
the capital cost are the capital gain (G-08 applies the inclusion rate). The accounts: the asset
type's three accounts, the system accounts *Asset disposal proceeds clearing* (1320) and *Gain or
loss on disposal of assets* (4510) and the tax book's *Accumulated CCA* (1790) — added from the
chart template when the chart predates them (``disposal_accounts``).

**Tax side** (I-05-T05) — the disposition (``TaxFigures.disposition``, the lesser of the proceeds
and the capital cost of the part disposed) goes to the asset's CCA class **pool** of the tax year
that contains the disposal date (``tax_year_of``: tax years are named by the calendar year they end
in, I-03-T02): ``feed_pool(…)`` adds it to the pool's ``dispositions`` and takes it off the stored
``closing_ucc`` (so closing = UCC before CCA − claim still holds), creating the year's pool — rolled
forward from the previous year first (I-03-T06) — when the class has none; ``unfeed`` (a reversal,
I-05-T07) takes it back out. The CCA claim of that tax year is marked changed (G-08 out of date,
``cca_feed.mark_changed``). A tax year whose CCA claim is **posted** is refused naming it
(``assets.disposal.cca_posted``): reopen the claim first. Proceeds above the capital cost are
the **capital gain** — ``AssetDisposal.capital_gain`` and its flag ``has_capital_gain``; only the
capital cost leaves the class. Recapture and terminal loss are evaluated at the year end on the CCA
schedule (I-03-T10), never here. ``pool_effect`` gives the preview the class's UCC before and
after the disposition.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .book import ZERO, BookSettings, IncompleteSettings, cents, stop_month
from .disposal_models import HUNDRED
from .models import AssetType, FixedAsset

#: Refusals answered with HTTP 409 by the API (the state of the books, not the input).
CONFLICT_CODES = frozenset(
    {
        "assets.disposal.after_run",
        "assets.disposal.cca_posted",
        "assets.disposal.locked",
        "assets.disposal.not_registered",
    }
)


class DisposalRefused(ValidationError):
    """A disposal can't be previewed, posted or reversed (code ``assets.disposal.…``)."""


def refuse(message: str, code: str, **params: Any) -> DisposalRefused:
    return DisposalRefused(message % params if params else message, code=code)


def human_date(day: dt.date) -> str:
    from .runs import human_date as run_date

    return run_date(day)


@dataclass(frozen=True)
class CatchUp:
    """The amortization charged to the disposal date (module docstring)."""

    #: First and last day of the months charged (None when nothing is charged).
    start: dt.date | None
    end: dt.date | None
    months: int
    amount: Decimal
    #: Accumulated amortization before the catch-up (where the runs left the asset) and after it.
    accumulated_before: Decimal
    accumulated: Decimal
    #: Accumulated amortization at the start of the fiscal year of the asset's last month (the
    #: declining-balance year basis the rest of a partially disposed asset continues on).
    year_opening: Decimal | None
    #: The first day of the first month not amortized (``book.stop_month``).
    stop: dt.date
    #: The period end of the asset's last posted run line, if any.
    last_run_end: dt.date | None


def book_settings(asset: FixedAsset, disposal_date: dt.date | None = None) -> BookSettings:
    """The asset's accounting-book settings, ending on ``disposal_date``."""
    try:
        settings = BookSettings.of(asset)
    except IncompleteSettings as missing:
        raise refuse(
            _("%(asset)s can't be amortized to the disposal date: %(fields)s missing."),
            "assets.disposal.incomplete",
            asset=str(asset),
            fields=", ".join(missing.fields),
        ) from missing
    return replace(settings, disposal_date=disposal_date) if disposal_date else settings


def catch_up(organisation: Any, asset: FixedAsset, disposal_date: dt.date) -> CatchUp:
    """The asset's amortization from its position to ``disposal_date`` (module docstring)."""
    from .runs import FiscalYears, asset_line, month_end, positions

    settings = book_settings(asset, disposal_date)
    position = positions(organisation, [asset])[asset.pk]
    stop = stop_month(disposal_date, settings.convention)
    assert stop is not None  # noqa: S101 — a disposal date always stops the asset
    if position.last_end is not None and position.last_end >= stop:
        raise refuse(
            _(
                "Depreciation of %(asset)s is posted to %(posted)s, after its last month before a "
                "disposal on %(date)s. Roll back the depreciation runs after %(last)s first, then "
                "post the disposal."
            ),
            "assets.disposal.after_run",
            asset=str(asset),
            posted=human_date(position.last_end),
            date=human_date(disposal_date),
            last=human_date(stop - dt.timedelta(days=1)),
        )
    accumulated = Decimal(position.accumulated)
    line = asset_line(
        asset, settings, position, month_end(disposal_date), FiscalYears(organisation)
    )
    if line is None:
        year_opening = (
            Decimal(position.year_opening) if position.year_opening is not None else accumulated
        )
        return CatchUp(
            None, None, 0, ZERO, accumulated, accumulated, year_opening, stop, position.last_end
        )
    return CatchUp(
        start=line.period_start,
        end=stop - dt.timedelta(days=1),
        months=line.months,
        amount=line.amount,
        accumulated_before=accumulated,
        accumulated=line.closing_accumulated,
        year_opening=line.year_opening_accumulated,
        stop=stop,
        last_run_end=position.last_end,
    )


# ---- book gain or loss and the journal (I-05-T04) -----------------------------------------------


def share(amount: Decimal, cost_pct: Decimal) -> Decimal:
    """``cost_pct`` % of ``amount`` half-up to the cent (all of it at 100 %)."""
    amount, pct = Decimal(amount), Decimal(cost_pct)
    if pct == HUNDRED:
        return cents(amount)
    return cents(amount * pct / HUNDRED)


@dataclass(frozen=True)
class BookFigures:
    """The accounting book of a disposal (module docstring)."""

    cost_pct: Decimal
    cost_before: Decimal
    cost_disposed: Decimal
    catch_up: Decimal
    accum_before: Decimal
    accum_disposed: Decimal
    proceeds: Decimal

    @property
    def nbv(self) -> Decimal:
        return self.cost_disposed - self.accum_disposed

    @property
    def gain_loss(self) -> Decimal:
        """Proceeds − NBV: positive a gain, negative a loss."""
        return self.proceeds - self.nbv

    @property
    def cost_after(self) -> Decimal:
        return self.cost_before - self.cost_disposed

    @property
    def accum_after(self) -> Decimal:
        return self.accum_before - self.accum_disposed

    @property
    def is_full(self) -> bool:
        return self.cost_pct == HUNDRED


def book_figures(
    *,
    cost_before: Decimal,
    accum_before: Decimal,
    proceeds: Decimal,
    cost_pct: Decimal = HUNDRED,
    catch_up: Decimal = ZERO,
) -> BookFigures:
    """The book figures of disposing ``cost_pct`` % of an asset carrying ``cost_before`` with
    ``accum_before`` accumulated amortization (catch-up included) for ``proceeds``."""
    pct = Decimal(cost_pct)
    return BookFigures(
        cost_pct=pct,
        cost_before=cents(cost_before),
        cost_disposed=share(cost_before, pct),
        catch_up=cents(catch_up),
        accum_before=cents(accum_before),
        accum_disposed=share(accum_before, pct),
        proceeds=cents(proceeds),
    )


@dataclass(frozen=True)
class TaxFigures:
    """The tax book of a disposal: what leaves the CCA class (I-05-T05)."""

    capital_cost: Decimal
    proceeds: Decimal

    @property
    def disposition(self) -> Decimal:
        """The lesser of the proceeds and the capital cost (ITA s. 13(21) "proceeds of
        disposition" as Schedule 8 takes them out of the class)."""
        return min(self.proceeds, self.capital_cost)

    @property
    def capital_gain(self) -> Decimal:
        """Proceeds above the capital cost (0.00 when none)."""
        return max(self.proceeds - self.capital_cost, ZERO)

    @property
    def accumulated_cca(self) -> Decimal:
        """What accumulated CCA gives up so the tax book's UCC falls by the disposition only."""
        return self.capital_cost - self.disposition


def tax_figures(capital_cost: Decimal, proceeds: Decimal) -> TaxFigures:
    return TaxFigures(capital_cost=cents(capital_cost), proceeds=cents(proceeds))


@dataclass(frozen=True)
class DisposalAccounts:
    cost: Any
    accumulated: Any
    expense: Any
    clearing: Any
    gain_loss: Any
    accumulated_cca: Any


def _role_account(organisation: Any, role: str, actor: Any = None) -> Any:
    """The organisation's account for ``role``: an older chart's template account of the role
    (by its template reference, without a role yet) is given the role; else it is added from the
    template."""
    from numo9.ledger.models import Account
    from numo9.ledger.template import ensure_system_account, get_template
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        found = Account._base_manager.filter(
            organisation=organisation, system_role=role, deleted_at__isnull=True
        ).first()
        if found is not None:
            return found
        row = get_template("ca_v1").row_for_role(role)
        if row is not None:
            adopted = Account._base_manager.filter(
                organisation=organisation,
                template_ref=f"ca_v1:{row.code}",
                system_role="",
                deleted_at__isnull=True,
            ).first()
            if adopted is not None and adopted.status != "archived":
                adopted.system_role = role
                adopted.save()
                return adopted
        province = get_settings(organisation).physical_province or "ON"
    return ensure_system_account(organisation, role, province=province, actor=actor)


def disposal_accounts(
    organisation: Any, asset_type: AssetType, actor: Any = None
) -> DisposalAccounts:
    """The accounts of a disposal of an asset of ``asset_type`` (module docstring)."""
    from numo9.ledger.models import SystemRole

    return DisposalAccounts(
        cost=asset_type.cost_account,
        accumulated=asset_type.accum_dep_account,
        expense=asset_type.dep_expense_account,
        clearing=_role_account(organisation, SystemRole.DISPOSAL_CLEARING, actor),
        gain_loss=_role_account(organisation, SystemRole.DISPOSAL_GAIN_LOSS, actor),
        accumulated_cca=_role_account(organisation, SystemRole.ACCUMULATED_CCA, actor),
    )


#: The ledger source of a disposal's journal (and, copied, of its reversal).
SOURCE_TYPE = "assets.disposal"
#: The process that posts the disposal journal (tax-book lines: ``ledger.policy``).
CALLER = "disposal"


def journal_spec(
    *,
    asset: FixedAsset,
    disposal_date: dt.date,
    book: BookFigures,
    tax: TaxFigures,
    accounts: DisposalAccounts,
    source_id: str = "",
    narration: str = "",
) -> Any:
    """The disposal's journal (module docstring)."""
    from numo9.ledger.models import Book, JournalType
    from numo9.ledger.validation import JournalSpec, LineSpec

    label = str(asset)
    lines: list[Any] = []

    def add(account: Any, debit: Decimal, credit: Decimal, book_: str, text: str) -> None:
        if debit > 0 or credit > 0:
            lines.append(
                LineSpec(account, debit=debit, credit=credit, book=book_, description=text)
            )

    if book.catch_up > 0:
        text = _("Amortization to the disposal date — %(asset)s") % {"asset": label}
        add(accounts.expense, book.catch_up, ZERO, Book.ACCOUNTING, text)
        add(accounts.accumulated, ZERO, book.catch_up, Book.ACCOUNTING, text)
    add(
        accounts.accumulated,
        book.accum_disposed,
        ZERO,
        Book.ACCOUNTING,
        _("Accumulated amortization removed — %(asset)s") % {"asset": label},
    )
    add(
        accounts.clearing,
        book.proceeds,
        ZERO,
        Book.BOTH,
        _("Proceeds of disposal — %(asset)s") % {"asset": label},
    )
    add(
        accounts.cost,
        ZERO,
        book.cost_disposed,
        Book.BOTH,
        _("Cost removed — %(asset)s") % {"asset": label},
    )
    gain = book.gain_loss
    add(
        accounts.gain_loss,
        -gain if gain < 0 else ZERO,
        gain if gain > 0 else ZERO,
        Book.ACCOUNTING,
        (_("Gain on disposal — %(asset)s") if gain > 0 else _("Loss on disposal — %(asset)s"))
        % {"asset": label},
    )
    add(
        accounts.accumulated_cca,
        tax.accumulated_cca,
        ZERO,
        Book.TAX,
        _("Capital cost above the disposition — %(asset)s") % {"asset": label},
    )
    add(
        accounts.gain_loss,
        ZERO,
        tax.capital_gain,
        Book.TAX,
        _("Capital gain — %(asset)s") % {"asset": label},
    )
    return JournalSpec(
        date=disposal_date,
        type=JournalType.ASSET_DISPOSAL,
        narration=narration or _("Disposal of %(asset)s") % {"asset": label},
        source_type=SOURCE_TYPE,
        source_id=source_id,
        lines=tuple(lines),
    )


# ---- tax side: the CCA pool (I-05-T05) -----------------------------------------------------------


def tax_year_of(organisation: Any, day: dt.date) -> int:
    """The tax year containing ``day``: named by the calendar year it ends in (I-03-T02)."""
    from .tax_year import TaxYear

    year = TaxYear.of(organisation, day.year)
    return day.year if day <= year.end else day.year + 1


def class_no_of(asset: FixedAsset) -> str:
    if asset.cca_class is None:
        raise refuse(
            _("%(asset)s has no CCA class: choose its class before disposing of it."),
            "assets.disposal.no_class",
            asset=str(asset),
        )
    return str(asset.cca_class.class_no)


def _refuse_posted_claim(organisation: Any, tax_year: int) -> Any:
    from .cca_claims import claim_set_of
    from .cca_models import ClaimStatus

    claims = claim_set_of(organisation, tax_year)
    if claims is not None and claims.status == ClaimStatus.POSTED:
        raise refuse(
            _(
                "The CCA claim for the tax year %(year)s is posted: reopen it before a disposal "
                "changes its class pools."
            ),
            "assets.disposal.cca_posted",
            year=tax_year,
        )
    return claims


@dataclass(frozen=True)
class PoolEffect:
    """A class pool's UCC before CCA without and with the disposition (the preview)."""

    tax_year: int
    class_no: str
    ucc_before: Decimal
    ucc_after: Decimal
    exists: bool


def pool_effect(
    organisation: Any, tax_year: int, class_no: str, disposition: Decimal
) -> PoolEffect:
    """The class's UCC before CCA as stored, and after taking ``disposition`` out (nothing is
    saved; the opening a missing pool would roll forward with is the previous closing UCC)."""
    from .cca_models import CCAPool
    from .tax_year import CENT

    with org_context_of(organisation):
        pool = CCAPool.objects.filter(tax_year=tax_year, class_no=class_no).first()
        if pool is not None:
            before = pool.ucc_before_cca
            exists = True
        else:
            previous = CCAPool.objects.filter(tax_year=tax_year - 1, class_no=class_no).first()
            before = Decimal(previous.closing_ucc) if previous is not None else ZERO
            exists = False
    before = Decimal(before).quantize(CENT)
    return PoolEffect(tax_year, class_no, before, before - Decimal(disposition), exists)


def org_context_of(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    return org_context(organisation)


def feed_pool(
    organisation: Any, tax_year: int, class_no: str, disposition: Decimal, *, reason: str
) -> Any:
    """Add ``disposition`` (negative to take it back) to the class pool of ``tax_year`` (module
    docstring); returns the pool. Runs in the caller's transaction."""
    from .cca_claims import roll_forward
    from .cca_feed import mark_changed
    from .cca_models import CCAPool, OpeningSource

    claims = _refuse_posted_claim(organisation, tax_year)
    amount = cents(disposition)
    roll_forward(organisation, tax_year)
    with org_context_of(organisation):
        pool = (
            CCAPool.objects.select_for_update().filter(tax_year=tax_year, class_no=class_no).first()
        )
        if pool is None:
            pool = CCAPool(
                organisation=organisation,
                tax_year=tax_year,
                class_no=class_no,
                opening_source=OpeningSource.ROLLED,
            )
        pool.dispositions = max(Decimal(pool.dispositions) + amount, ZERO)
        pool.closing_ucc = Decimal(pool.closing_ucc) - amount
        pool.save()
    if claims is not None:
        mark_changed(claims, reason)
    return pool


def unfeed_pool(organisation: Any, tax_year: int, class_no: str, disposition: Decimal) -> Any:
    """Take a reversed disposal's disposition back out of its pool (I-05-T07)."""
    return feed_pool(
        organisation, tax_year, class_no, -Decimal(disposition), reason="disposal_reversed"
    )


__all__ = [
    "CALLER",
    "CONFLICT_CODES",
    "SOURCE_TYPE",
    "BookFigures",
    "CatchUp",
    "DisposalAccounts",
    "DisposalRefused",
    "TaxFigures",
    "book_figures",
    "catch_up",
    "class_no_of",
    "disposal_accounts",
    "feed_pool",
    "journal_spec",
    "pool_effect",
    "share",
    "tax_figures",
    "tax_year_of",
    "unfeed_pool",
]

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
type's three accounts, the system accounts *Asset disposal proceeds clearing* (2320) and *Gain or
loss on disposal of assets* (4510) and the tax book's *Accumulated CCA* (1790) — added from the
chart template when the chart predates them (``disposal_accounts``).

**Tax side** (I-05-T05) — the disposition (``TaxFigures.disposition``, the lesser of the proceeds
and the capital cost of the part disposed) goes to the asset's CCA class **pool** of the tax year
that contains the disposal date (``tax_year_of``: tax years are named by the calendar year they end
in, I-03-T02): ``feed_pool(…)`` adds it to the pool's ``dispositions`` and takes it off the stored
``closing_ucc`` (so closing = UCC before CCA − claim still holds), creating the year's pool —
rolled forward from the previous year first (I-03-T06) — when the class has none; ``unfeed`` (a
reversal, I-05-T07) takes it back out. Since I-03-T05 a pool computed from the register is
recomputed instead (``cca_compute.compute_pools`` reads the posted disposals), and only a pool
whose figures were entered as filed is kept in step by hand. The CCA claim of that tax year is
marked changed (G-08 out of date, ``cca_feed.mark_changed``). A tax year whose CCA claim is
**posted** is refused naming it (``assets.disposal.cca_posted``): reopen the claim first. Proceeds
above the capital cost are the **capital gain** — ``AssetDisposal.capital_gain`` and its flag
``has_capital_gain``; only the capital cost leaves the class. Recapture and terminal loss are
evaluated at the year end on the CCA schedule (I-03-T10), never here. ``pool_effect`` gives the
preview the class's UCC before and after the disposition.

**Preview and post** (I-05-T06) — ``DisposalRequest`` is what the person enters: date, type,
proceeds (or a foreign amount: translated at the rate of the disposal date, R-01
``resolve_rate`` — or the rate given — half-up to the cent), part disposed, the linked invoice /
receive money, the asset a trade-in went towards, notes. ``check_request`` refuses, each with a
stable code: an asset that isn't registered (a draft, or disposed of already —
``assets.disposal.not_registered``); a date before the asset went into service, in the future, or
before the asset's last disposal; an unknown type; a part outside 0 < % ≤ 100; negative proceeds;
a missing rate; and a date **on or before the GL lock** that applies to the person (A-05) — the
message names it: "GL locked to 30 Jun 2026: …" (``assets.disposal.locked``). ``preview`` then
works out the catch-up, both books, the class pool before / after and the journal — **writing
nothing** (only a missing system account of the chart template may be added).

``post_disposal`` does the same inside **one transaction** holding the depreciation runs' advisory
lock of the organisation (``runs.serialise_runs``: a run and a disposal never interleave): the
journal through the ledger's posting service (C-02 ``post_journal``, caller ``disposal``, lock
module GL — a closed period or a lock set meanwhile is answered with the same named refusal), the
``AssetDisposal`` row with every figure of the preview, the asset's status (Disposed when the whole
asset goes; a partial disposal leaves it Registered), the class pool (``feed_pool``) and the event
``assets.disposal.posted`` — all or nothing. What is posted is the preview's figures by
construction (the same function).

**Partial disposals afterwards** — ``carried(organisation, assets)`` gives a partially disposed
asset's cost still carried (cost − every posted disposal's cost removed), its residual value
shrunk in proportion, and where its amortization resumes (``resume_from``: the month after the
disposal's last amortized month, with the accumulated amortization left and the fiscal year's
opening for declining balance). The depreciation runs read it (``runs.positions`` and the settings
of ``runs.preview``), so the next run charges only the rest; the register ↔ GL reconciliation and
the continuity report count each disposal's cost and accumulated amortization out on its date
(``disposal_cost`` / ``disposal_accumulated``, registered in ``AssetsConfig.ready``).

**Reverse** (I-05-T07) — ``reverse_disposal(disposal, reason=…, user=…)`` undoes a posted disposal
while its period is open: only the asset's **latest** posted disposal (``not_latest``), only when
no posted run charged the rest of a partially disposed asset after it (``after_run``: roll that
run back first), only with a **reason** of 10 characters at least, only while the disposal date is
after the GL lock (the same named refusal) and the CCA claim of its tax year isn't posted
(``cca_posted``). Under the runs' advisory lock and in one transaction: the journal is reversed
through the ledger (``ledger.services.reverse``: the mirror entry dated the disposal date, the
original marked Reversed — never edited or deleted), so the asset's cost, accumulated amortization
(catch-up included) and NBV are back in the books; the disposal becomes *Reversed* with the
reversal journal, who, when and the reason; a fully disposed asset is Registered again; the
disposition is taken back out of the class pool (``unfeed_pool``), so the UCC is restored; the
event ``assets.disposal.reversed`` keeps the reason and both journals. The depreciation runs then
continue from the asset's last run line as if it had never been disposed of.

**Proceeds by an invoice or receive money** (I-05-T08) — the sale's own document puts the proceeds
in the clearing account: an invoice (D-03a) or a receive-money transaction (F-01) with its line
coded to *Asset disposal proceeds clearing* credits it; the disposal debits it. Linking the
document (``DisposalRequest.invoice`` / ``bank_transaction``) makes the disposal's proceeds
exactly what the document put there (``linked_proceeds``: the accounting-book credit − debit of the
posted journal lines of the document — source ``sales.invoice`` / ``banking.banktransaction``,
revisions and voids included — on the clearing account, with its foreign currency when the lines
carry one), so the **clearing account nets to 0**. Refused, each naming the document: both linked
at once (``one_link``), a document that puts nothing in the clearing account (a draft, a void, a
line coded elsewhere — ``link_not_clearing``), a document already linked to another posted
disposal (``link_taken``: the proceeds would count twice), proceeds typed that differ from the
document's (``link_amount``). Without a link the proceeds wait in the clearing account until the
receipt coded to it arrives. ``open_proceeds`` lists the documents with proceeds not yet linked
(the drawer's picker).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .book import ZERO, BookSettings, IncompleteSettings, cents, stop_month
from .disposal_models import HUNDRED, AssetDisposal, DisposalKind, DisposalStatus
from .models import AssetStatus, AssetType, FixedAsset

#: Refusals answered with HTTP 409 by the API (the state of the books, not the input).
CONFLICT_CODES = frozenset(
    {
        "assets.disposal.after_run",
        "assets.disposal.cca_posted",
        "assets.disposal.locked",
        "assets.disposal.not_latest",
        "assets.disposal.not_posted",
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


def book_settings(
    asset: FixedAsset, disposal_date: dt.date | None = None, state: Carried | None = None
) -> BookSettings:
    """The asset's accounting-book settings (of the part still carried after earlier partial
    disposals), ending on ``disposal_date``."""
    try:
        settings = BookSettings.of(asset)
    except IncompleteSettings as missing:
        raise refuse(
            _("%(asset)s can't be amortized to the disposal date: %(fields)s missing."),
            "assets.disposal.incomplete",
            asset=str(asset),
            fields=", ".join(missing.fields),
        ) from missing
    settings = carried_settings(settings, state)
    return replace(settings, disposal_date=disposal_date) if disposal_date else settings


def catch_up(organisation: Any, asset: FixedAsset, disposal_date: dt.date) -> CatchUp:
    """The asset's amortization from its position to ``disposal_date`` (module docstring)."""
    from .runs import FiscalYears, asset_line, month_end, positions

    settings = book_settings(asset, disposal_date, carried(organisation, [asset]).get(asset.pk))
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
    #: The book cost removed (the cost account's credit, both books); the capital cost is lower
    #: only for a class with a cost limit (Class 10.1).
    book_cost: Decimal | None = None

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
        """What accumulated CCA gives up so the tax book's UCC falls by the disposition only (the
        cost line removes the book cost from both books)."""
        cost = self.capital_cost if self.book_cost is None else self.book_cost
        return cost - self.disposition


def tax_figures(
    capital_cost: Decimal, proceeds: Decimal, book_cost: Decimal | None = None
) -> TaxFigures:
    return TaxFigures(
        capital_cost=cents(capital_cost),
        proceeds=cents(proceeds),
        book_cost=None if book_cost is None else cents(book_cost),
    )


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
    from .cca_compute import compute_pools
    from .cca_feed import mark_changed
    from .cca_models import CCAPool, OpeningSource

    claims = _refuse_posted_claim(organisation, tax_year)
    amount = cents(disposition)
    roll_forward(organisation, tax_year)
    with org_context_of(organisation):
        pool = (
            CCAPool.objects.select_for_update().filter(tax_year=tax_year, class_no=class_no).first()
        )
        if pool is not None and pool.entered:  # figures entered as filed: kept in step by hand
            pool.dispositions = max(Decimal(pool.dispositions) + amount, ZERO)
            pool.closing_ucc = Decimal(pool.closing_ucc) - amount
            pool.save()
    if pool is None or not pool.entered:  # I-03-T05: computed from the register's disposals
        compute_pools(organisation, tax_year)
        with org_context_of(organisation):
            pool = CCAPool.objects.filter(tax_year=tax_year, class_no=class_no).first()
            if pool is None:  # a class with neither flows nor UCC: an empty pool
                pool = CCAPool(
                    organisation=organisation,
                    tax_year=tax_year,
                    class_no=class_no,
                    opening_source=OpeningSource.ROLLED,
                )
                pool.save()
    if claims is not None:
        mark_changed(claims, reason)
    return pool


def unfeed_pool(organisation: Any, tax_year: int, class_no: str, disposition: Decimal) -> Any:
    """Take a reversed disposal's disposition back out of its pool (I-05-T07)."""
    return feed_pool(
        organisation, tax_year, class_no, -Decimal(disposition), reason="disposal_reversed"
    )


# ---- partially disposed assets (I-05-T06) -------------------------------------------------------


@dataclass(frozen=True)
class Carried:
    """What is left of a partially disposed asset (module docstring)."""

    cost: Decimal
    residual: Decimal
    resume_from: dt.date | None
    accumulated: Decimal
    year_opening: Decimal | None


def carried(organisation: Any, assets: list[FixedAsset]) -> dict[int, Carried]:
    """The part still carried of each asset with posted disposals (module docstring)."""
    by_id = {asset.pk: asset for asset in assets}
    if not by_id:
        return {}
    found: dict[int, Carried] = {}
    with org_context_of(organisation):
        rows = AssetDisposal.objects.filter(
            asset_id__in=list(by_id), status=DisposalStatus.POSTED
        ).order_by("asset_id", "disposal_date", "created_at", "pk")
        for row in rows:
            asset = by_id[row.asset_id]
            previous = found.get(asset.pk)
            cost = (previous.cost if previous else Decimal(asset.cost)) - Decimal(row.cost_disposed)
            whole = Decimal(asset.cost)
            residual = cents(Decimal(asset.residual_value or 0) * cost / whole) if whole else ZERO
            found[asset.pk] = Carried(
                cost=cost,
                residual=residual,
                resume_from=row.resume_from,
                accumulated=Decimal(row.accum_before) - Decimal(row.accum_disposed),
                year_opening=row.year_opening_after,
            )
    return found


def carried_settings(settings: BookSettings, state: Carried | None) -> BookSettings:
    """``settings`` for the part still carried."""
    if state is None:
        return settings
    return replace(settings, cost=state.cost, residual=min(state.residual, state.cost))


def resumed_position(state: Carried, last_end: dt.date | None) -> Any:
    """Where the runs continue a partially disposed asset: after the disposal, unless a later run
    already charged it (``runs.Position``)."""
    from .runs import Position

    if state.resume_from is None or (last_end is not None and last_end >= state.resume_from):
        return None
    return Position(
        start=state.resume_from,
        accumulated=state.accumulated,
        year_opening=state.year_opening,
        last_end=state.resume_from - dt.timedelta(days=1),
    )


def disposal_accumulated(organisation: Any, as_of: dt.date) -> tuple[dict[int, Decimal], set[int]]:
    """The reconciliation's accumulated source: per asset type, the catch-ups charged less the
    accumulated amortization removed by posted disposals dated on or before ``as_of``; and every
    disposal journal and reversal dated on or before it (explained)."""
    from django.db.models import F, Sum

    with org_context_of(organisation):
        amounts = {
            row["asset_type_id"]: Decimal(row["net"] or ZERO)
            for row in AssetDisposal.objects.filter(
                status=DisposalStatus.POSTED, disposal_date__lte=as_of
            )
            .values("asset_type_id")
            .annotate(net=Sum(F("catch_up") - F("accum_disposed")))
            .order_by("asset_type_id")
        }
        entries: set[int] = set()
        for journal, reversal in AssetDisposal.objects.filter(disposal_date__lte=as_of).values_list(
            "journal_id", "reversal_journal_id"
        ):
            entries.add(journal)
            if reversal is not None:
                entries.add(reversal)
    return amounts, entries


def disposal_cost(organisation: Any, as_of: dt.date) -> dict[int, Decimal]:
    """The reconciliation's cost source: per asset type, the cost removed by posted disposals
    dated on or before ``as_of``."""
    from django.db.models import Sum

    with org_context_of(organisation):
        return {
            row["asset_type_id"]: -Decimal(row["cost"] or ZERO)
            for row in AssetDisposal.objects.filter(
                status=DisposalStatus.POSTED, disposal_date__lte=as_of
            )
            .values("asset_type_id")
            .annotate(cost=Sum("cost_disposed"))
            .order_by("asset_type_id")
        }


@dataclass(frozen=True)
class Moves:
    """An asset's disposals before and within a continuity period."""

    cost_before: Decimal = ZERO
    cost_within: Decimal = ZERO
    catch_up_before: Decimal = ZERO
    catch_up_within: Decimal = ZERO
    removed_before: Decimal = ZERO
    removed_within: Decimal = ZERO


def continuity_moves(organisation: Any, date_from: dt.date, date_to: dt.date) -> dict[int, Moves]:
    """Per asset, posted disposals' cost removed, catch-up and accumulated removed before
    ``date_from`` and from ``date_from`` to ``date_to`` (the continuity report, I-02-T10)."""
    from django.db.models import Q, Sum

    def total(field: str, when: Q) -> Any:
        return Sum(field, filter=when)

    before, within = Q(disposal_date__lt=date_from), Q(disposal_date__gte=date_from)
    with org_context_of(organisation):
        rows = (
            AssetDisposal.objects.filter(status=DisposalStatus.POSTED, disposal_date__lte=date_to)
            .values("asset_id")
            .annotate(
                cost_before=total("cost_disposed", before),
                cost_within=total("cost_disposed", within),
                catch_up_before=total("catch_up", before),
                catch_up_within=total("catch_up", within),
                removed_before=total("accum_disposed", before),
                removed_within=total("accum_disposed", within),
            )
            .order_by("asset_id")
        )
        return {
            row["asset_id"]: Moves(
                **{
                    key: Decimal(row[key] or ZERO)
                    for key in (
                        "cost_before",
                        "cost_within",
                        "catch_up_before",
                        "catch_up_within",
                        "removed_before",
                        "removed_within",
                    )
                }
            )
            for row in rows
        }


# ---- request, preview, post (I-05-T06) -----------------------------------------------------------


@dataclass(frozen=True)
class DisposalRequest:
    """What the person enters (module docstring)."""

    disposal_date: dt.date
    kind: str = DisposalKind.SALE
    proceeds: Decimal = ZERO
    cost_pct: Decimal = HUNDRED
    currency: str = ""
    foreign_proceeds: Decimal | None = None
    exchange_rate: Decimal | None = None
    invoice: Any = None
    bank_transaction: Any = None
    trade_in_for: Any = None
    notes: str = ""


@dataclass(frozen=True)
class Proceeds:
    amount: Decimal
    currency: str = ""
    foreign: Decimal | None = None
    rate: Decimal | None = None
    rate_date: dt.date | None = None
    rate_source: str = ""


@dataclass(frozen=True)
class DisposalPreview:
    """Both books of a disposal, as ``post_disposal`` posts them (module docstring)."""

    asset: FixedAsset
    request: DisposalRequest
    proceeds: Proceeds
    catch_up: CatchUp
    book: BookFigures
    tax: TaxFigures
    tax_year: int
    class_no: str
    pool: PoolEffect
    accounts: DisposalAccounts
    journal: Any
    residual_after: Decimal

    @property
    def resume_from(self) -> dt.date | None:
        return None if self.book.is_full else self.catch_up.stop

    @property
    def year_opening_after(self) -> Decimal | None:
        opening = self.catch_up.year_opening
        if self.book.is_full or opening is None:
            return None
        return Decimal(opening) - share(Decimal(opening), self.book.cost_pct)


def field_refusal(field: str, message: str, code: str, **params: Any) -> DisposalRefused:
    text = message % params if params else message
    return DisposalRefused({field: [ValidationError(text, code=code)]})


def lock_refusal(organisation: Any, day: dt.date, user: Any = None) -> DisposalRefused | None:
    """The refusal naming the lock date that stops a disposal (or its reversal) dated ``day``."""
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    from .runs import LOCK_NAMES, person_of

    violation = check_lock(organisation, LockModule.GL, day, person_of(user))
    if violation is None:
        return None
    return refuse(
        _(
            "%(module)s locked to %(lock)s: a disposal dated %(date)s can't be posted or reversed. "
            "Choose a later date, or ask someone who manages lock dates."
        ),
        "assets.disposal.locked",
        module=LOCK_NAMES.get(violation.module, str(LockModule(violation.module).label)),
        lock=human_date(violation.date),
        date=human_date(day),
    )


def posting_refusal(error: Any, day: dt.date) -> DisposalRefused:
    detail = getattr(error, "detail", None)
    reason = str(detail.get("detail", "")) if isinstance(detail, dict) else str(error)
    return refuse(
        _("A disposal dated %(date)s can't be posted: %(reason)s"),
        "assets.disposal.locked",
        date=human_date(day),
        reason=reason,
    )


def last_disposal(organisation: Any, asset: FixedAsset) -> AssetDisposal | None:
    with org_context_of(organisation):
        found: AssetDisposal | None = (
            AssetDisposal.objects.filter(asset=asset, status=DisposalStatus.POSTED)
            .order_by("-disposal_date", "-created_at", "-pk")
            .first()
        )
        return found


def resolve_proceeds(organisation: Any, request: DisposalRequest) -> Proceeds:
    """The proceeds in CAD: as entered, or the foreign amount at the rate of the disposal date."""
    from numo9.currencies.rates import RateMissing, base_currency, resolve_rate

    currency = (request.currency or "").upper()
    if not currency or currency == base_currency(organisation).upper():
        return Proceeds(cents(request.proceeds))
    if request.foreign_proceeds is None or Decimal(request.foreign_proceeds) < 0:
        raise field_refusal(
            "foreign_proceeds",
            _("Enter the proceeds in %(currency)s (0.00 or more)."),
            "assets.disposal.proceeds",
            currency=currency,
        )
    foreign = cents(Decimal(request.foreign_proceeds))
    if request.exchange_rate is not None:
        rate, day, source = Decimal(request.exchange_rate), request.disposal_date, "manual"
    else:
        try:
            found = resolve_rate(organisation, currency, request.disposal_date)
        except RateMissing as missing:
            raise field_refusal(
                "exchange_rate", missing.messages[0], "assets.disposal.rate_missing"
            ) from missing
        rate, day, source = found.rate, found.rate_date, found.source
    if rate <= 0:
        raise field_refusal(
            "exchange_rate", _("Enter a rate above zero."), "assets.disposal.rate_missing"
        )
    return Proceeds(cents(foreign * rate), currency, foreign, rate, day, source)


@dataclass(frozen=True)
class LinkedProceeds:
    """What a linked invoice or receive money put in the clearing account."""

    kind: str  # "invoice" | "receive"
    document: Any
    label: str
    date: dt.date
    amount: Decimal
    currency: str = ""
    foreign: Decimal | None = None


def _document_source(document: Any) -> tuple[str, str]:
    from numo9.sales.models import Invoice

    if isinstance(document, Invoice):
        return "sales.invoice", str(document.public_id)
    return "banking.banktransaction", str(document.public_id)


def _document_label(document: Any) -> str:
    from numo9.sales.models import Invoice

    if isinstance(document, Invoice):
        return str(_("Invoice %(number)s") % {"number": document.number or _("draft")})
    reference = f" {document.reference}" if document.reference else ""
    return str(
        _("Receive money %(date)s%(reference)s")
        % {
            "date": human_date(document.date),
            "reference": reference,
        }
    )


def linked_proceeds(organisation: Any, document: Any) -> LinkedProceeds:
    """The proceeds ``document`` (an invoice or a bank transaction) put in the clearing account."""
    from django.db.models import F, Sum

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Book, SystemRole
    from numo9.sales.models import Invoice

    clearing = _role_account(organisation, SystemRole.DISPOSAL_CLEARING)
    source_type, source_id = _document_source(document)
    with org_context_of(organisation):
        rows = posted_lines(
            Book.ACCOUNTING, accounts=[clearing.pk], organisation=organisation
        ).filter(entry__source_type=source_type, entry__source_id=source_id)
        found = rows.aggregate(amount=Sum(F("credit") - F("debit")), foreign=Sum("foreign_amount"))
        currencies = {
            str(code)
            for code in rows.exclude(currency__isnull=True)
            .exclude(currency="")
            .values_list("currency", flat=True)
        }
    amount = cents(Decimal(found["amount"] or ZERO))
    currency = currencies.pop() if len(currencies) == 1 else ""
    foreign = (
        -cents(Decimal(found["foreign"])) if currency and found["foreign"] is not None else None
    )
    return LinkedProceeds(
        kind="invoice" if isinstance(document, Invoice) else "receive",
        document=document,
        label=_document_label(document),
        date=document.date,
        amount=amount,
        currency=currency,
        foreign=foreign,
    )


def check_link(organisation: Any, request: DisposalRequest) -> LinkedProceeds | None:
    """The linked document's proceeds, checked (module docstring)."""
    if request.invoice is None and request.bank_transaction is None:
        return None
    if request.invoice is not None and request.bank_transaction is not None:
        raise field_refusal(
            "invoice",
            _("Link the invoice or the receive money the proceeds came in by, not both."),
            "assets.disposal.one_link",
        )
    document = request.invoice if request.invoice is not None else request.bank_transaction
    field = "invoice" if request.invoice is not None else "bank_transaction"
    if document.organisation_id != organisation.pk:
        raise field_refusal(
            field, _("Choose a document of this organisation."), "assets.disposal.link"
        )
    linked = linked_proceeds(organisation, document)
    if linked.amount <= 0:
        raise field_refusal(
            field,
            _(
                "%(document)s puts nothing in the asset disposal proceeds clearing account: code "
                "the sale's line to that account (and post it), or record the disposal without "
                "the link."
            ),
            "assets.disposal.link_not_clearing",
            document=linked.label,
        )
    lookup = {"invoice": document} if field == "invoice" else {"bank_transaction": document}
    with org_context_of(organisation):
        taken = (
            AssetDisposal.objects.filter(status=DisposalStatus.POSTED, **lookup)
            .select_related("asset")
            .first()
        )
    if taken is not None:
        raise field_refusal(
            field,
            _(
                "%(document)s is already the proceeds of the disposal of %(asset)s: the "
                "proceeds would count twice."
            ),
            "assets.disposal.link_taken",
            document=linked.label,
            asset=str(taken.asset),
        )
    typed = cents(Decimal(request.proceeds or 0))
    if typed not in (ZERO, linked.amount):
        raise field_refusal(
            "proceeds",
            _(
                "%(document)s puts %(amount)s in the clearing account: the proceeds are "
                "%(amount)s (or leave them empty)."
            ),
            "assets.disposal.link_amount",
            document=linked.label,
            amount=f"{linked.amount:,.2f}",
        )
    return linked


def open_proceeds(organisation: Any) -> list[LinkedProceeds]:
    """Posted invoices and receive-money transactions with proceeds in the clearing account not
    linked to a posted disposal yet, newest first."""
    from django.db.models import F, Sum

    from numo9.banking.models import BankTransaction
    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Book, SystemRole
    from numo9.sales.models import Invoice

    clearing = _role_account(organisation, SystemRole.DISPOSAL_CLEARING)
    with org_context_of(organisation):
        sources = (
            posted_lines(Book.ACCOUNTING, accounts=[clearing.pk], organisation=organisation)
            .filter(entry__source_type__in=("sales.invoice", "banking.banktransaction"))
            .values("entry__source_type", "entry__source_id")
            .annotate(net=Sum(F("credit") - F("debit")))
            .filter(net__gt=0)
        )
        wanted = {(row["entry__source_type"], row["entry__source_id"]) for row in sources}
        linked = AssetDisposal.objects.filter(status=DisposalStatus.POSTED)
        taken_invoices = set(linked.exclude(invoice=None).values_list("invoice_id", flat=True))
        taken_receipts = set(
            linked.exclude(bank_transaction=None).values_list("bank_transaction_id", flat=True)
        )
        invoices = Invoice.objects.filter(
            public_id__in=[ref for kind, ref in wanted if kind == "sales.invoice"]
        ).exclude(pk__in=taken_invoices)
        receipts = BankTransaction.objects.filter(
            public_id__in=[ref for kind, ref in wanted if kind == "banking.banktransaction"]
        ).exclude(pk__in=taken_receipts)
        documents = [*invoices, *receipts]
    found = [linked_proceeds(organisation, document) for document in documents]
    return sorted(found, key=lambda item: (item.date, item.label), reverse=True)


def check_request(
    organisation: Any,
    asset: FixedAsset,
    request: DisposalRequest,
    *,
    today: dt.date | None = None,
    user: Any = None,
) -> Proceeds:
    """Refuse a disposal the books can't take (module docstring); returns the proceeds in CAD."""
    if asset.status != AssetStatus.REGISTERED or asset.deleted_at is not None:
        raise refuse(
            _("%(asset)s is %(status)s: only a registered asset can be disposed of."),
            "assets.disposal.not_registered",
            asset=str(asset),
            status=str(asset.get_status_display()).lower(),
        )
    day = request.disposal_date
    if request.kind not in DisposalKind.values:
        raise field_refusal(
            "kind", _("Choose sale, scrap, trade-in or lost."), "assets.disposal.kind"
        )
    pct = Decimal(request.cost_pct)
    if not Decimal(0) < pct <= HUNDRED or pct != pct.quantize(Decimal("0.01")):
        raise field_refusal(
            "cost_pct",
            _("Enter the part disposed as a percentage above 0 and up to 100 (two decimals)."),
            "assets.disposal.cost_pct",
        )
    if Decimal(request.proceeds or 0) < 0:
        raise field_refusal(
            "proceeds", _("Proceeds can't be negative."), "assets.disposal.proceeds"
        )
    started = asset.in_service_date or asset.purchase_date
    if started is not None and day < started:
        raise field_refusal(
            "disposal_date",
            _("%(asset)s went into service on %(start)s: dispose of it on that day or later."),
            "assets.disposal.date_before_service",
            asset=str(asset),
            start=human_date(started),
        )
    if today is None:
        from django.utils import timezone

        from numo9.orgsettings.locks import local_date

        today = local_date(organisation, timezone.now())
    if day > today:
        raise field_refusal(
            "disposal_date",
            _("%(date)s is in the future: record the disposal when it has happened."),
            "assets.disposal.date_future",
            date=human_date(day),
        )
    previous = last_disposal(organisation, asset)
    if previous is not None and day < previous.disposal_date:
        raise field_refusal(
            "disposal_date",
            _("Part of %(asset)s was disposed of on %(last)s: a later disposal can't be earlier."),
            "assets.disposal.before_last_disposal",
            asset=str(asset),
            last=human_date(previous.disposal_date),
        )
    if request.trade_in_for is not None and request.trade_in_for.pk == asset.pk:
        raise field_refusal(
            "trade_in_for",
            _("An asset can't be traded in for itself: choose the new asset."),
            "assets.disposal.trade_in_for",
        )
    locked = lock_refusal(organisation, day, user)
    if locked is not None:
        raise locked
    linked = check_link(organisation, request)
    if linked is not None:  # I-05-T08: the proceeds are what the document put in the clearing
        if linked.currency and linked.foreign:
            rate = (linked.amount / linked.foreign).quantize(Decimal("0.0000000001"))
            return Proceeds(linked.amount, linked.currency, linked.foreign, rate, linked.date)
        return Proceeds(linked.amount)
    return resolve_proceeds(organisation, request)


def capital_cost_of(asset: FixedAsset, cost_before: Decimal, cost_pct: Decimal) -> Decimal:
    """The capital cost of the part disposed: the asset's cost (up to its class's cost limit,
    Class 10.1) in proportion to what is still carried, times the part disposed."""
    whole = Decimal(asset.cost)
    capped = whole
    cap = getattr(asset.cca_class, "cost_cap", None)
    if cap is not None:
        capped = min(whole, Decimal(cap))
    carried_capital = cents(capped * Decimal(cost_before) / whole) if whole else ZERO
    return share(carried_capital, cost_pct)


def preview(
    organisation: Any,
    asset: FixedAsset,
    request: DisposalRequest,
    *,
    today: dt.date | None = None,
    user: Any = None,
    source_id: str = "",
) -> DisposalPreview:
    """Both books of the disposal (module docstring); nothing is written."""
    proceeds = check_request(organisation, asset, request, today=today, user=user)
    state = carried(organisation, [asset]).get(asset.pk)
    catch = catch_up(organisation, asset, request.disposal_date)
    cost_before = state.cost if state is not None else Decimal(asset.cost)
    book = book_figures(
        cost_before=cost_before,
        accum_before=catch.accumulated,
        proceeds=proceeds.amount,
        cost_pct=request.cost_pct,
        catch_up=catch.amount,
    )
    tax = tax_figures(
        capital_cost_of(asset, cost_before, book.cost_pct), book.proceeds, book.cost_disposed
    )
    class_no = class_no_of(asset)
    tax_year = tax_year_of(organisation, request.disposal_date)
    _refuse_posted_claim(organisation, tax_year)
    accounts = disposal_accounts(organisation, asset.asset_type, person_of_user(user))
    spec = journal_spec(
        asset=asset,
        disposal_date=request.disposal_date,
        book=book,
        tax=tax,
        accounts=accounts,
        source_id=source_id,
    )
    residual = state.residual if state is not None else Decimal(asset.residual_value or 0)
    return DisposalPreview(
        asset=asset,
        request=request,
        proceeds=proceeds,
        catch_up=catch,
        book=book,
        tax=tax,
        tax_year=tax_year,
        class_no=class_no,
        pool=pool_effect(organisation, tax_year, class_no, tax.disposition),
        accounts=accounts,
        journal=spec,
        residual_after=residual - share(residual, book.cost_pct),
    )


def person_of_user(user: Any) -> Any:
    from .runs import person_of

    return person_of(user)


def post_disposal(
    organisation: Any,
    asset: FixedAsset,
    request: DisposalRequest,
    *,
    user: Any = None,
    today: dt.date | None = None,
) -> AssetDisposal:
    """Post the disposal (module docstring): journal, disposal, asset, pool — one transaction."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.orgsettings.locks import LockedPeriod

    from .runs import journal_label, serialise_runs

    person = person_of_user(user)
    with org_context_of(organisation), transaction.atomic(), acting_as(person):
        serialise_runs(organisation)
        locked: FixedAsset = (
            FixedAsset.objects.select_for_update(of=("self",))
            .select_related("asset_type", "cca_class")
            .get(pk=asset.pk)
        )
        disposal = AssetDisposal(organisation=organisation, asset=locked)
        result = preview(
            organisation,
            locked,
            request,
            today=today,
            user=person,
            source_id=str(disposal.public_id),
        )
        try:
            entry = post_journal(
                result.journal, organisation=organisation, user=person, caller=CALLER
            )
        except (LockedPeriod, PeriodClosed) as error:
            raise posting_refusal(error, request.disposal_date) from error
        book, tax = result.book, result.tax
        disposal.asset_type = locked.asset_type
        disposal.disposal_date = request.disposal_date
        disposal.kind = request.kind
        disposal.status = DisposalStatus.POSTED
        disposal.proceeds = book.proceeds
        disposal.currency = result.proceeds.currency
        disposal.foreign_proceeds = result.proceeds.foreign
        disposal.exchange_rate = result.proceeds.rate
        disposal.cost_pct = book.cost_pct
        disposal.invoice = request.invoice
        disposal.bank_transaction = request.bank_transaction
        disposal.trade_in_for = request.trade_in_for
        disposal.notes = (request.notes or "")[:500]
        disposal.cost_before = book.cost_before
        disposal.cost_disposed = book.cost_disposed
        disposal.catch_up = book.catch_up
        disposal.catch_up_from = result.catch_up.start
        disposal.catch_up_months = result.catch_up.months
        disposal.accum_before = book.accum_before
        disposal.accum_disposed = book.accum_disposed
        disposal.nbv_disposed = book.nbv
        disposal.gain_loss = book.gain_loss
        disposal.resume_from = result.resume_from
        disposal.year_opening_after = result.year_opening_after
        disposal.tax_year = result.tax_year
        disposal.cca_class_no = result.class_no
        disposal.capital_cost = tax.capital_cost
        disposal.tax_disposition = tax.disposition
        disposal.capital_gain = tax.capital_gain
        disposal.journal = entry
        disposal.posted_at = timezone.now()
        disposal.posted_by = person
        disposal.created_by = person
        disposal.save()
        if book.is_full:
            locked.status = AssetStatus.DISPOSED
            locked.save()
        feed_pool(
            organisation,
            result.tax_year,
            result.class_no,
            tax.disposition,
            reason="disposal_posted",
        )
        audit.record(
            "assets.disposal.posted",
            obj=disposal,
            meta={
                "asset": locked.number,
                "date": request.disposal_date.isoformat(),
                "kind": request.kind,
                "cost_pct": f"{book.cost_pct:.2f}",
                "proceeds": f"{book.proceeds:.2f}",
                "gain_loss": f"{book.gain_loss:.2f}",
                "catch_up": f"{book.catch_up:.2f}",
                "tax_disposition": f"{tax.disposition:.2f}",
                "capital_gain": f"{tax.capital_gain:.2f}",
                "journal": journal_label(entry),
            },
            actor=person,
        )
        return disposal


# ---- reverse (I-05-T07) --------------------------------------------------------------------------

#: The shortest reason accepted for a reversal.
MIN_REASON = 10


def reverse_disposal(disposal: AssetDisposal, *, reason: str, user: Any = None) -> AssetDisposal:
    """Reverse ``disposal`` (module docstring)."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import reverse
    from numo9.orgsettings.locks import LockedPeriod

    from .run_models import DepreciationLine, RunStatus
    from .runs import journal_label, serialise_runs

    person = person_of_user(user)
    organisation = disposal.organisation
    reason = " ".join((reason or "").split())
    if len(reason) < MIN_REASON:
        raise field_refusal(
            "reason",
            _("Say why the disposal is reversed (%(min)s characters at least)."),
            "assets.disposal.reason_required",
            min=MIN_REASON,
        )
    with org_context_of(organisation), transaction.atomic(), acting_as(person):
        serialise_runs(organisation)
        locked: AssetDisposal = (
            AssetDisposal.objects.select_for_update(of=("self",))
            .select_related("asset", "journal")
            .get(pk=disposal.pk)
        )
        asset = locked.asset
        if locked.status != DisposalStatus.POSTED:
            raise refuse(
                _("This disposal of %(asset)s is %(status)s already."),
                "assets.disposal.not_posted",
                asset=str(asset),
                status=str(locked.get_status_display()).lower(),
            )
        latest = last_disposal(organisation, asset)
        if latest is not None and latest.pk != locked.pk:
            raise refuse(
                _(
                    "%(asset)s was disposed of again on %(date)s: reverse that disposal first "
                    "(disposals are reversed newest first)."
                ),
                "assets.disposal.not_latest",
                asset=str(asset),
                date=human_date(latest.disposal_date),
            )
        if locked.resume_from is not None:
            charged = (
                DepreciationLine.objects.filter(
                    asset=asset,
                    run__status=RunStatus.POSTED,
                    period_end__gte=locked.resume_from,
                    deleted_at__isnull=True,
                )
                .order_by("-period_end")
                .values_list("period_end", flat=True)
                .first()
            )
            if charged is not None:
                raise refuse(
                    _(
                        "Depreciation of the rest of %(asset)s is posted to %(posted)s, after this "
                        "disposal. Roll back the depreciation runs after %(date)s first."
                    ),
                    "assets.disposal.after_run",
                    asset=str(asset),
                    posted=human_date(charged),
                    date=human_date(locked.resume_from - dt.timedelta(days=1)),
                )
        refused = lock_refusal(organisation, locked.disposal_date, person)
        if refused is not None:
            raise refused
        assert locked.journal is not None  # noqa: S101 — a posted disposal has its journal
        _refuse_posted_claim(organisation, locked.tax_year)
        try:
            reversal = reverse(
                locked.journal,
                date=locked.disposal_date,
                narration=_("Reversal of the disposal of %(asset)s — %(reason)s")
                % {"asset": str(asset), "reason": reason},
                user=person,
            )
        except (LockedPeriod, PeriodClosed) as error:
            raise posting_refusal(error, locked.disposal_date) from error
        locked.status = DisposalStatus.REVERSED
        locked.reversal_journal = reversal
        locked.reversed_at = timezone.now()
        locked.reversed_by = person
        locked.reversal_reason = reason[:500]
        locked.save()
        # The pool after the disposal is Reversed (a computed pool no longer counts it).
        unfeed_pool(organisation, locked.tax_year, locked.cca_class_no, locked.tax_disposition)
        if asset.status == AssetStatus.DISPOSED:
            asset.status = AssetStatus.REGISTERED
            asset.save()
        audit.record(
            "assets.disposal.reversed",
            obj=locked,
            meta={
                "asset": asset.number,
                "date": locked.disposal_date.isoformat(),
                "journal": journal_label(locked.journal),
                "reversal": journal_label(reversal),
                "tax_disposition": f"{locked.tax_disposition:.2f}",
                "reason": reason[:500],
            },
            actor=person,
        )
        return locked


def can_reverse(disposal: AssetDisposal, user: Any = None) -> tuple[bool, str]:
    """Whether the Undo link shows, and why not (the Disposed tab, I-05-T10)."""
    if disposal.status != DisposalStatus.POSTED:
        return False, ""
    organisation = disposal.organisation
    latest = last_disposal(organisation, disposal.asset)
    if latest is not None and latest.pk != disposal.pk:
        return False, _("A later disposal of the asset must be reversed first.")
    locked = lock_refusal(organisation, disposal.disposal_date, user)
    if locked is not None:
        return False, locked.messages[0]
    from .cca_claims import claim_set_of
    from .cca_models import ClaimStatus

    claims = claim_set_of(organisation, disposal.tax_year)
    if claims is not None and claims.status == ClaimStatus.POSTED:
        return False, _("The CCA claim for the tax year %(year)s is posted: reopen it first.") % {
            "year": disposal.tax_year
        }
    return True, ""


__all__ = [
    "CALLER",
    "CONFLICT_CODES",
    "SOURCE_TYPE",
    "BookFigures",
    "Carried",
    "CatchUp",
    "DisposalPreview",
    "DisposalRequest",
    "LinkedProceeds",
    "DisposalAccounts",
    "DisposalRefused",
    "TaxFigures",
    "book_figures",
    "can_reverse",
    "carried",
    "catch_up",
    "check_request",
    "class_no_of",
    "continuity_moves",
    "disposal_accumulated",
    "disposal_cost",
    "disposal_accounts",
    "feed_pool",
    "journal_spec",
    "linked_proceeds",
    "open_proceeds",
    "pool_effect",
    "post_disposal",
    "preview",
    "reverse_disposal",
    "share",
    "tax_figures",
    "tax_year_of",
    "unfeed_pool",
]

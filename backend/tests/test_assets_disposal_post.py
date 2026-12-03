"""I-05-T06 — posting a disposal: one journal in both books, the disposal, the asset and the class
pool in one transaction; a date on or before the GL lock is refused naming the lock."""

from __future__ import annotations

import datetime as dt
import threading
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from numo9.assets.continuity import continuity
from numo9.assets.disposals import DisposalRefused, DisposalRequest, post_disposal, preview
from numo9.assets.models import AssetDisposal, AssetStatus, CCAPool, FixedAsset
from numo9.assets.reconciliation import reconcile
from numo9.assets.runs import post_run
from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart, posted_journal
from .cca_helpers import pool
from .depreciation_helpers import lock, registered_asset

D = Decimal
DAY = dt.date(2026, 11, 20)
TODAY = dt.date(2026, 12, 31)


def books(name: str = "Maple & Pine Supply Co.") -> tuple[Any, Any]:
    """The desk (10,000.00 SL 84 months from 1 Jul 2026) bought by a journal, runs to 31 Aug,
    and its Class 8 pool (opening 9,000.00)."""
    org = org_with_chart(name)
    desk = registered_asset(org)
    posted_journal(org, [("1620", "10000.00", "0"), ("1010", "0", "10000.00")])
    post_run(org, dt.date(2026, 8, 31), today=TODAY)
    pool(org, 2026, "8", opening_ucc="9000.00", closing_ucc="9000.00", opening_source="entered")
    return org, desk


def journal_lines(org: Any, entry_id: int) -> list[tuple[str, D, D, str]]:
    with org_context(org):
        entry = JournalEntry.objects.get(pk=entry_id)
        return [
            (line.account.code, line.debit, line.credit, line.book)
            for line in entry.lines.select_related("account").order_by("line_no")
        ]


@pytest.mark.django_db
def test_sale_posts_journal_disposal_asset_and_pool_together() -> None:
    from numo9.audit.models import AuditEvent

    org, desk = books()
    request = DisposalRequest(disposal_date=DAY, kind="sale", proceeds=D("8000.00"))
    shown = preview(org, desk, request, today=TODAY)
    disposal = post_disposal(org, desk, request, today=TODAY)
    with org_context(org):
        asset = FixedAsset.objects.get(pk=desk.pk)
        fed = CCAPool.objects.get(tax_year=2026, class_no="8")
        event = AuditEvent.objects.get(
            action="assets.disposal.posted", object_id=str(disposal.public_id)
        )
        entry = JournalEntry.objects.get(pk=disposal.journal_id)
    assert asset.status == AssetStatus.DISPOSED
    # Preview = posted.
    assert (
        (disposal.catch_up, disposal.accum_disposed, disposal.nbv_disposed)
        == (
            shown.book.catch_up,
            shown.book.accum_disposed,
            shown.book.nbv,
        )
        == (D("357.14"), D("595.24"), D("9404.76"))
    )
    assert disposal.gain_loss == shown.book.gain_loss == D("-1404.76")
    assert disposal.catch_up_from == dt.date(2026, 9, 1) and disposal.catch_up_months == 3
    assert (disposal.tax_year, disposal.cca_class_no, disposal.tax_disposition) == (
        2026,
        "8",
        D("8000.00"),
    )
    assert not disposal.has_capital_gain and disposal.resume_from is None
    assert entry.type == "asset_disposal" and entry.date == DAY
    assert entry.source_type == "assets.disposal" and entry.source_id == str(disposal.public_id)
    assert journal_lines(org, entry.pk) == [
        ("6500", D("357.14"), D("0.00"), "accounting"),
        ("1621", D("0.00"), D("357.14"), "accounting"),
        ("1621", D("595.24"), D("0.00"), "accounting"),
        ("2320", D("8000.00"), D("0.00"), "both"),
        ("1620", D("0.00"), D("10000.00"), "both"),
        ("4510", D("1404.76"), D("0.00"), "accounting"),
        ("1790", D("2000.00"), D("0.00"), "tax"),
    ]
    assert [line[:3] for line in journal_lines(org, entry.pk)] == [
        (line.account.code, line.debit, line.credit) for line in _validated(org, shown)
    ]
    assert (fed.dispositions, fed.closing_ucc) == (D("8000.00"), D("1000.00"))
    assert event.meta["gain_loss"] == "-1404.76" and event.meta["tax_disposition"] == "8000.00"
    # The register still ties to the GL: cost and accumulated amortization both out.
    tied = reconcile(org, TODAY)
    assert tied.balanced and tied.register_cost == tied.gl_cost == D("0.00")
    assert tied.register_accum == tied.gl_accum == D("0.00")
    before = reconcile(org, dt.date(2026, 11, 19))
    assert before.balanced and before.register_cost == D("10000.00")
    # The continuity report rolls the asset out on its date and still ties to the GL.
    report = continuity(org, dt.date(2026, 1, 1), TODAY)
    total = report.total
    assert (total.additions, total.cost_disposals, total.closing_cost) == (
        D("10000.00"),
        D("10000.00"),
        D("0.00"),
    )
    assert (total.charge, total.accum_disposals, total.closing_accum) == (
        D("595.24"),  # 238.10 by the runs + 357.14 caught up by the disposal
        D("595.24"),
        D("0.00"),
    )
    assert report.ties
    later = continuity(org, dt.date(2027, 1, 1), dt.date(2027, 1, 31))
    assert later.rows == []  # disposed of entirely before the period


def _validated(org: Any, shown: Any) -> Any:
    from numo9.ledger.validation import validate_journal

    with org_context(org):
        return validate_journal(shown.journal, org).lines


@pytest.mark.django_db
def test_partial_disposal_keeps_the_rest_amortizing() -> None:
    org, desk = books()
    request = DisposalRequest(
        disposal_date=DAY, kind="sale", proceeds=D("3000.00"), cost_pct=D("40")
    )
    disposal = post_disposal(org, desk, request, today=TODAY)
    with org_context(org):
        assert FixedAsset.objects.get(pk=desk.pk).status == AssetStatus.REGISTERED
    assert (disposal.cost_disposed, disposal.accum_disposed, disposal.gain_loss) == (
        D("4000.00"),
        D("238.10"),
        D("-761.90"),
    )
    assert disposal.resume_from == dt.date(2026, 12, 1)
    december = post_run(org, dt.date(2026, 12, 31), today=TODAY)
    # The rest: 6,000.00 over the 79 months left, on its straight-line path → 71.43.
    assert december.run.total == D("71.43")
    assert reconcile(org, TODAY).balanced
    assert reconcile(org, TODAY).register_cost == D("6000.00")


@pytest.mark.django_db
def test_disposal_on_or_before_the_gl_lock_is_refused_naming_it() -> None:
    org, desk = books()
    lock(org, dt.date(2026, 11, 30))
    request = DisposalRequest(disposal_date=DAY, kind="scrap")
    for attempt in (preview, post_disposal):
        with pytest.raises(DisposalRefused) as refused:
            attempt(org, desk, request, today=TODAY)
        assert refused.value.code == "assets.disposal.locked"
        assert refused.value.messages[0].startswith("GL locked to 30 Nov 2026")
    with org_context(org):
        assert not AssetDisposal.objects.exists()
        assert not JournalEntry.objects.filter(type="asset_disposal").exists()
        assert FixedAsset.objects.get(pk=desk.pk).status == AssetStatus.REGISTERED
        assert CCAPool.objects.get(tax_year=2026, class_no="8").dispositions == D("0.00")
    # A disposal after the lock posts.
    assert post_disposal(
        org, desk, DisposalRequest(disposal_date=dt.date(2026, 12, 1), kind="scrap"), today=TODAY
    ).gain_loss == D("-9285.71")  # December amortized too (full month)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("values", "field", "code"),
    [
        ({"disposal_date": dt.date(2026, 6, 30)}, "disposal_date", "date_before_service"),
        ({"disposal_date": dt.date(2027, 1, 1)}, "disposal_date", "date_future"),
        ({"kind": "donated"}, "kind", "kind"),
        ({"cost_pct": D("0")}, "cost_pct", "cost_pct"),
        ({"cost_pct": D("100.5")}, "cost_pct", "cost_pct"),
        ({"proceeds": D("-1")}, "proceeds", "proceeds"),
        ({"currency": "USD", "foreign_proceeds": D("100")}, "exchange_rate", "rate_missing"),
    ],
)
def test_input_refusals_name_the_field(values: dict[str, Any], field: str, code: str) -> None:
    org = org_with_chart()
    desk = registered_asset(org)
    request = DisposalRequest(**{"disposal_date": DAY, **values})
    with pytest.raises(DisposalRefused) as refused:
        preview(org, desk, request, today=TODAY)
    assert refused.value.error_dict[field][0].code == f"assets.disposal.{code}"


@pytest.mark.django_db
def test_draft_disposed_and_earlier_than_last_disposal_are_refused() -> None:
    org, desk = books()
    draft = registered_asset(org, name="Draft", status="draft")
    with pytest.raises(DisposalRefused) as not_registered:
        preview(org, draft, DisposalRequest(disposal_date=DAY), today=TODAY)
    assert not_registered.value.code == "assets.disposal.not_registered"
    post_disposal(org, desk, DisposalRequest(disposal_date=DAY, cost_pct=D("50")), today=TODAY)
    with pytest.raises(DisposalRefused) as earlier:
        preview(org, desk, DisposalRequest(disposal_date=dt.date(2026, 11, 2)), today=TODAY)
    assert earlier.value.error_dict["disposal_date"][0].code == (
        "assets.disposal.before_last_disposal"
    )
    post_disposal(org, desk, DisposalRequest(disposal_date=DAY), today=TODAY)  # the rest
    with org_context(org):
        desk.refresh_from_db()
    with pytest.raises(DisposalRefused) as disposed:
        preview(org, desk, DisposalRequest(disposal_date=DAY), today=TODAY)
    assert disposed.value.code == "assets.disposal.not_registered"


@pytest.mark.django_db
def test_foreign_proceeds_are_translated_at_the_rate_of_the_date() -> None:
    org, desk = books()
    request = DisposalRequest(
        disposal_date=DAY,
        proceeds=D("0"),
        currency="USD",
        foreign_proceeds=D("6000.00"),
        exchange_rate=D("1.3684"),
    )
    disposal = post_disposal(org, desk, request, today=TODAY)
    assert disposal.proceeds == D("8210.40")  # 6,000.00 × 1.3684
    assert (disposal.currency, disposal.foreign_proceeds) == ("USD", D("6000.00"))
    assert disposal.exchange_rate == D("1.3684")


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_disposals_one_posts_one_is_refused() -> None:
    org, desk = books()
    outcomes: list[str] = []
    barrier = threading.Barrier(2)

    def attempt() -> None:
        try:
            barrier.wait()
            post_disposal(org, desk, DisposalRequest(disposal_date=DAY), today=TODAY)
            outcomes.append("posted")
        except DisposalRefused as refused:
            outcomes.append(str(refused.code))
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["assets.disposal.not_registered", "posted"]
    with org_context(org):
        assert AssetDisposal.objects.count() == 1
        assert JournalEntry.objects.filter(type="asset_disposal").count() == 1

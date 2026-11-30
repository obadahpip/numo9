"""Shared helpers for the projects tests (J-01)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.contacts.models import Contact
from numo9.projects.models import Project, ProjectTask
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def customer(organisation: Organisation, name: str = "Birchwood Homes", **fields: Any) -> Contact:
    with org_context(organisation):
        contact = Contact(
            organisation=organisation, display_name=name, roles=["customer"], **fields
        )
        contact.save()
        return contact


def project(
    organisation: Organisation,
    code: str = "RENO-24",
    name: str = "Kitchen renovation",
    **fields: Any,
) -> Project:
    """Create and save a project (runs every save rule)."""
    with org_context(organisation):
        made = Project(organisation=organisation, code=code, name=name, **fields)
        made.save()
        return made


def task(target: Project, name: str, **fields: Any) -> ProjectTask:
    with org_context(target.organisation):
        made = ProjectTask(organisation=target.organisation, project=target, name=name, **fields)
        made.save()
        return made


# ---- the P&L fixture (J-01-T05, T07, T10) -----------------------------------------------------

NOV = (dt.date(2026, 11, 1), dt.date(2026, 11, 30))


def pnl_books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    """An organisation with two projects and posted lines whose P&L is known:

    ============  =====================================================  =========  ==========
    date          line                                                    RENO-24    FIT-07
    ============  =====================================================  =========  ==========
    Oct 28        revenue 500.00 (before November)                        rev 500
    Nov 3         revenue 4,000.00 (RENO) + 1,000.00 (FIT), AR            rev 4,000  rev 1,000
    Nov 4         materials 1,200.00 (RENO), bank                         cost 1,200
    Nov 9         subcontractor 800.00 (FIT), bank                        cost 800
    Nov 12        materials 300.00 (RENO) — then reversed on Nov 13       0          (reversal)
    Nov 18        credit note: revenue −250.00 (RENO)                     rev −250
    Nov 20        deposit 2,000.00 (RENO) on a liability: not P&L         —
    Nov 22        materials 100.00 (FIT) — a draft: not posted            —
    Nov 24        materials 50.00 without a project                       —          —
    Dec 2         materials 75.00 (RENO, after November)                 cost 75
    ============  =====================================================  =========  ==========

    November: RENO-24 revenue 3,750.00, direct cost 1,200.00, margin 2,550.00 (68.0 %);
    FIT-07 revenue 1,000.00, cost 800.00, margin 200.00 (20.0 %).
    """
    from numo9.ledger.services import post_journal, reverse, save_draft
    from numo9.ledger.validation import JournalSpec, LineSpec
    from tests.ledger_helpers import account

    org = Organisation.objects.create(name=name)
    reno = project(org, "RENO-24", "Kitchen renovation", target_margin_pct=Decimal("25"))
    fit = project(org, "FIT-07", "Store fit-out", target_margin_pct=Decimal("30"))
    with org_context(org):
        bank = account(org, "1000", "Chequing", subtype="bank")
        ar = account(org, "1200", "Accounts receivable", subtype="current_asset")
        deposits = account(org, "2400", "Customer deposits", subtype="current_liability")
        sales = account(org, "4000", "Sales", subtype="revenue")
        materials = account(org, "5100", "Job materials")
        subcontract = account(org, "5200", "Subcontractors")

        def post(day: dt.date, *lines: LineSpec) -> Any:
            return post_journal(JournalSpec(date=day, lines=lines))

        d = Decimal
        post(
            dt.date(2026, 10, 28),
            LineSpec(ar, debit=d("500")),
            LineSpec(sales, credit=d("500"), project=reno),
        )
        post(
            dt.date(2026, 11, 3),
            LineSpec(ar, debit=d("5000")),
            LineSpec(sales, credit=d("4000"), project=reno),
            LineSpec(sales, credit=d("1000"), project=fit),
        )
        post(
            dt.date(2026, 11, 4),
            LineSpec(materials, debit=d("1200"), project=reno),
            LineSpec(bank, credit=d("1200")),
        )
        post(
            dt.date(2026, 11, 9),
            LineSpec(subcontract, debit=d("800"), project=fit),
            LineSpec(bank, credit=d("800")),
        )
        wrong = post(
            dt.date(2026, 11, 12),
            LineSpec(materials, debit=d("300"), project=reno),
            LineSpec(bank, credit=d("300")),
        )
        reverse(wrong, date=dt.date(2026, 11, 13))
        post(
            dt.date(2026, 11, 18),
            LineSpec(sales, debit=d("250"), project=reno),
            LineSpec(ar, credit=d("250")),
        )
        post(
            dt.date(2026, 11, 20),
            LineSpec(bank, debit=d("2000")),
            LineSpec(deposits, credit=d("2000"), project=reno),
        )
        save_draft(
            JournalSpec(
                date=dt.date(2026, 11, 22),
                lines=(
                    LineSpec(materials, debit=d("100"), project=fit),
                    LineSpec(bank, credit=d("100")),
                ),
            )
        )
        post(
            dt.date(2026, 11, 24),
            LineSpec(materials, debit=d("50")),
            LineSpec(bank, credit=d("50")),
        )
        post(
            dt.date(2026, 12, 2),
            LineSpec(materials, debit=d("75"), project=reno),
            LineSpec(bank, credit=d("75")),
        )
    return {"org": org, "reno": reno, "fit": fit, "sales": sales, "materials": materials}

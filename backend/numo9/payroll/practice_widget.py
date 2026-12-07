"""Practice home tile "Payroll due / remittances due" (N-10-T07, V-04 widget registry).

A count widget of the practice home (``numo9.workspace.dashboard``): the organisations of the
dashboard's scope — "my organisations" (``mine``) or the whole practice for practice-wide roles —
whose payroll is due (a pay date within 14 days not posted, or overdue) or that have a source-
deduction remittance due, each counted once (``practice_overview.payroll_overview``, the same
query as the practice "Payroll" page, so the drill-down lists exactly the organisations counted).

- ``count`` — those organisations; ``items`` — one per organisation (id, name, state, payroll due,
  remittance due, next pay date, remittance due date), most urgent first;
- ``href`` — the drill-down: ``/p/<practice>/payroll?filter=attention`` (``&scope=mine`` when a
  practice-wide role looks at "my organisations");
- shown to payroll specialists (their practice role, or a practice group's role, V-02).

**Budget** (V-04-T10: the practice home < 1.5 s on 2,000 organisations): the candidates are the
directory rows of the scope with Payroll in their package (``OrgDirectorySummary.payroll_enabled``,
one query, no organisation-by-organisation work for clients without Payroll); only those are read
organisation by organisation (permission, schedules, runs, remittances).
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

KEY = "payroll_due"


def _mine(ctx: Any) -> bool:
    from numo9.workspace.dashboard import MINE

    return bool(ctx.scope == MINE)


def candidates(ctx: Any) -> set[int]:
    """The scope's directory rows with Payroll (one query)."""
    return set(ctx.rows.filter(payroll_enabled=True).values_list("organisation_id", flat=True))


def visible(ctx: Any) -> bool:
    """Payroll specialists only — by practice role or through a practice group (V-02) — so the
    practice home of admins and accountants with thousands of clients never pays for it (they
    have the practice Payroll page)."""
    from numo9.tenancy.models import PracticeRole
    from numo9.workspace.models import GroupStaffAssignment

    role = PracticeRole.PAYROLL_SPECIALIST
    if ctx.member.role == role:
        return True
    return GroupStaffAssignment.objects.filter(practice_member=ctx.member, role=role).exists()


def provider(ctx: Any) -> Any:
    from numo9.workspace.dashboard import WidgetAnswer

    from .practice_overview import payroll_overview

    mine = _mine(ctx)
    today = timezone.localdate(ctx.now)
    among = candidates(ctx)
    found = payroll_overview(ctx.user, ctx.practice, today, mine=mine, among=among)
    rows = [r for r in found if r.due]
    href = f"/p/{ctx.practice.public_id}/payroll?filter=attention"
    if mine and ctx.practice_wide:
        href += "&scope=mine"
    items = []
    for row in rows:
        nxt = row.next
        items.append(
            {
                "organisation_id": str(row.organisation.public_id),
                "organisation_name": row.organisation.name,
                "state": row.state,
                "payroll_due": row.payroll_due,
                "remittance_due": row.remittance_due,
                "pay_date": nxt.pay_date.isoformat() if nxt is not None else None,
                "remittance_due_date": (
                    row.remittance["due_date"].isoformat() if row.remittance else None
                ),
            }
        )
    return WidgetAnswer(count=len(rows), href=href, items=items)


def register() -> None:
    """Add the tile to the practice home (``PayrollConfig.ready``)."""
    from numo9.workspace.dashboard import COUNT, Widget, register_widget

    register_widget(
        Widget(
            KEY,
            _("Payroll due / remittances due"),
            COUNT,
            provider,
            description=_(
                "Organisations with a pay date in the next 14 days or overdue, or a source-"
                "deduction remittance due."
            ),
            visible=visible,
            order=15,
        )
    )

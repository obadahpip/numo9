"""The K-06 management-pack section "Financing" (FN-05-T16, wireframe FN-05.4 marker 6).

``financing`` — registered in the K-06 section registry (``numo9.packs.sections``) by
``FinanceConfig.ready``: one of the finance reports (option ``report``: loan continuity by default,
interest by loan, loan schedule summary, credit terms, shareholder loans) run for the pack's period
and book through the K-01 runner (``report_body``: the same figures as the screen and the exports;
the schedule summary is as at the pack's end date). Content kind ``report`` (plain JSON, stored as
the run's snapshot). Feature ``finance.reports.read``: the pack builder shows it as unavailable
without the Finance product. The finance KPIs are the H-13 section ``kpis_finance`` (registered by
``numo9.kpis.pack.register_group_section``).
"""

from __future__ import annotations

from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.packs.sections import OptionSpec, SectionContent, SectionContext, SectionType

KEY = "financing"
FEATURE = "finance.reports.read"
REPORTS = (
    "loan_continuity",
    "interest_by_loan",
    "loan_schedule_summary",
    "credit_terms_report",
    "shareholder_loans",
)


def render_financing(context: SectionContext) -> SectionContent:
    from numo9.packs.builtin_sections import report_params
    from numo9.reports.engine import registry
    from numo9.reports.runner import report_body

    report = registry.get(context.options.get("report") or REPORTS[0])
    body = report_body(
        context.organisation,
        report,
        report_params(report, context.params, {}),
        today=timezone.localdate(),
        language=context.language,
    )
    title = _("Financing — %(report)s") % {
        "report": str(body.get("header", {}).get("title") or report.name)
    }
    return SectionContent("report", title, body)


SECTION = SectionType(
    key=KEY,
    label=gettext_lazy("Financing"),
    description=gettext_lazy(
        "Loans and interest: loan continuity, interest by loan, the next 12 months' payments, "
        "credit terms or shareholder loans, for the pack's period and book."
    ),
    render=render_financing,
    options=(OptionSpec("report", "choice", default=REPORTS[0], choices=REPORTS),),
    feature=FEATURE,
    owner="finance",
    group="reports",
)


def register() -> None:
    from numo9.packs.sections import register_section

    register_section(SECTION)


__all__ = ["KEY", "REPORTS", "SECTION", "register", "render_financing"]

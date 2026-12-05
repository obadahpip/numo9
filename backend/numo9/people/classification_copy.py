"""Worker classification — disclaimer and guidance copy (N-11-T11).

Agreement 15.1: Numo9 records a documented determination; it does not give legal or tax advice.
The texts every classification screen, API answer and determination record shows live here as
gettext messages (en-CA source, fr-CA in ``locale/fr_CA``), so the questionnaire (N-11-T09), the
determination card (N-11-T10) and the API (N-11-T08) show the same words in the user's language:

- ``DISCLAIMER`` (full) and ``DISCLAIMER_SHORT`` (the banner) — software, not advice; the user
  decides and stays responsible; the CRA (CPP/EI ruling, form CPT1) or Revenu Québec decides
  officially;
- ``SUGGESTION_NOT_DECISION``, ``OUTCOME_HELP`` (per suggestion), ``INCOMPLETE``,
  ``TREATMENT_COPY`` (the plan's microcopy, per outcome), ``YTD_KEPT``, ``REASSESS``,
  ``EVIDENCE_HELP``;
- ``SEED_COPY`` — every text of the seeded factor set (``data/classification_factor_sets.json``:
  set name and Québec note, factor titles, guidance and Québec notes, questions, help and the
  "why" sentences) marked for translation, so ``localise()`` shows them in French. A test keeps
  this list equal to the seed. Texts of a set the client edits later show as written.

``guidance(quebec=…)`` returns the copy block for a screen; ``factor_set_copy`` the localised
questionnaire; ``rationale_lines`` the "why" list of a stored suggestion as sentences.
"""

# The seeded texts are kept on one line each, exactly as in the seed file (the test compares).
# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext, gettext_noop
from django.utils.translation import gettext_lazy as _

DISCLAIMER_SHORT = _(
    "Numo9 records your decision; it is not legal or tax advice. When in doubt, ask the CRA for "
    "a ruling (form CPT1) or Revenu Québec."
)
DISCLAIMER = _(
    "This questionnaire helps you document whether a worker is an employee or a self-employed "
    "contractor. Numo9 is software, not a legal or tax adviser: it suggests, you decide, and you "
    "remain responsible for the determination and the source deductions that follow. The CRA "
    "(ask for a CPP/EI ruling with form CPT1) or, in Québec, Revenu Québec makes the official "
    "decision."
)
SUGGESTION_NOT_DECISION = _(
    "This is a suggestion from your answers, not a decision. Confirm the outcome yourself, with "
    "an effective date and a reason."
)
INCOMPLETE = _("Answer at least one question of each factor to get a suggestion.")
OUTCOME_HELP = {
    "employee_leaning": _(
        "Most of the points go to employee: the answers point to an employment relationship."
    ),
    "contractor_leaning": _(
        "Most of the points go to contractor: the answers point to a self-employed worker."
    ),
    "inconclusive": _(
        "The answers don't clearly point either way. Review the factors, add evidence, or ask "
        "the CRA or Revenu Québec for a ruling."
    ),
}
TREATMENT_COPY = {
    "contractor": _(
        "Contractor treatment selected: no CPP, EI or income tax will be withheld, and payments "
        "will appear on a T4A."
    ),
    "employee": _(
        "Employee treatment selected: CPP or QPP, EI and income tax will be withheld (QPIP too in "
        "Québec), and earnings will appear on a T4 (and an RL-1 in Québec)."
    ),
}
YTD_KEPT = _(
    "Year-to-date earnings and deductions before the effective date stay on the worker's record "
    "and slips."
)
REASSESS = _(
    "A new assessment takes effect from its own date; earlier determinations are never changed."
)
EVIDENCE_HELP = _(
    "Attach what supports your answers: the agreement, invoices, a business registration. Files "
    "are virus-scanned and kept with the assessment."
)
RATIONALE_NOT_SURE = _("Not sure: %(question)s")
RATIONALE_MISSING = _("No answer yet for %(factor)s.")

#: Texts of the seeded factor set (marked for translation; see the module docstring).
SEED_COPY: tuple[str, ...] = (
    gettext_noop("CRA factors — employee or self-employed"),
    gettext_noop(
        "Québec: Revenu Québec decides under the Civil Code — a contract of employment (article 2085: work under the direction or control of the employer) or a contract for services (article 2098). Answer the same questions; subordination weighs most. When in doubt, ask Revenu Québec for a decision."
    ),
    gettext_noop("Intention"),
    gettext_noop(
        "What did both parties mean to create: an employment relationship or a business relationship? A written agreement helps, but the CRA looks at how the parties actually work together; the other factors check the intention."
    ),
    gettext_noop(
        "Is there a written agreement that says the worker is self-employed (an independent contractor)?"
    ),
    gettext_noop(
        "A contract for services, a consulting agreement or a statement in the hiring letter."
    ),
    gettext_noop("A written agreement says the worker is self-employed."),
    gettext_noop("No agreement says the worker is self-employed."),
    gettext_noop(
        "Does the worker run a business, for example with a business name, a GST/HST number or their own invoices?"
    ),
    gettext_noop("Registration with the CRA or the province, a website, business insurance."),
    gettext_noop("The worker runs a business: business name, GST/HST number or invoices."),
    gettext_noop("The worker doesn't run a business of their own."),
    gettext_noop(
        "Do both parties act as the agreement says (invoices instead of pay stubs, no vacation pay or benefits)?"
    ),
    gettext_noop(
        "If the agreement says self-employed but the worker is treated like the staff, the intention isn't confirmed."
    ),
    gettext_noop("Both parties act as a business relationship."),
    gettext_noop("The parties act like employer and employee, whatever the agreement says."),
    gettext_noop("Control"),
    gettext_noop(
        "Who decides how, when and where the work is done? An employer usually directs and supervises; a self-employed worker controls their own work and only delivers the agreed result. Hiring helpers or subcontracting at one's own cost is a sign of control too."
    ),
    gettext_noop(
        "In Québec, a relationship of subordination (the employer's power to direct and control the work) is the key test of a contract of employment (Civil Code, article 2085)."
    ),
    gettext_noop("Does your organisation decide how, when and where the work is done?"),
    gettext_noop("Your organisation decides how, when and where the work is done."),
    gettext_noop("The worker decides how, when and where to work."),
    gettext_noop("Can the worker refuse work or set their own hours?"),
    gettext_noop("The worker can refuse work and sets their own hours."),
    gettext_noop("The worker can't refuse work or set their own hours."),
    gettext_noop("Does your organisation train or supervise the worker day to day?"),
    gettext_noop("Your organisation trains or supervises the worker."),
    gettext_noop("The worker isn't trained or supervised by your organisation."),
    gettext_noop("Can the worker hire helpers or subcontract the work, at their own cost?"),
    gettext_noop("The worker can hire helpers or subcontract at their own cost."),
    gettext_noop("The worker must do the work personally."),
    gettext_noop("Tools and equipment"),
    gettext_noop(
        "Who provides and pays for the tools and equipment needed for the work? A self-employed worker usually brings their own and bears their cost; an employer usually provides them."
    ),
    gettext_noop("Does the worker supply the main tools and equipment needed for the work?"),
    gettext_noop("The worker supplies the main tools and equipment."),
    gettext_noop("Your organisation supplies the tools and equipment."),
    gettext_noop("Does the worker pay to buy, rent or maintain them, without being reimbursed?"),
    gettext_noop("The worker pays for the tools and equipment without reimbursement."),
    gettext_noop("The tools' costs are paid or reimbursed by your organisation."),
    gettext_noop(
        "Is the worker's investment in tools and equipment significant (a vehicle, specialised machinery)?"
    ),
    gettext_noop(
        "Small hand tools that employees commonly own don't count as a significant investment."
    ),
    gettext_noop("The worker has a significant investment in tools and equipment."),
    gettext_noop("Financial risk"),
    gettext_noop(
        "Can the worker lose money? A self-employed worker pays their own expenses, may have fixed costs whatever the work, and can lose money on a job. An employee is normally reimbursed and paid whatever the results."
    ),
    gettext_noop("Does the worker pay their own work expenses without reimbursement?"),
    gettext_noop("The worker pays their own expenses."),
    gettext_noop("Your organisation pays or reimburses the worker's expenses."),
    gettext_noop(
        "Can the worker lose money on the work (for example a fixed price that may not cover their costs)?"
    ),
    gettext_noop("The worker can lose money on the work."),
    gettext_noop("The worker can't lose money on the work."),
    gettext_noop("Is the worker paid a regular wage or salary, whatever the results?"),
    gettext_noop("The worker is paid a regular wage or salary."),
    gettext_noop("The worker is paid by the job or by results."),
    gettext_noop("Opportunity for profit"),
    gettext_noop(
        "Can the worker increase their profit by how they manage the work? A self-employed worker sets or negotiates prices, serves other clients and keeps what they save; an employee's pay doesn't depend on managing costs."
    ),
    gettext_noop("Can the worker set or negotiate the price for the work?"),
    gettext_noop("The worker sets or negotiates the price."),
    gettext_noop("Your organisation sets the pay."),
    gettext_noop("Does the worker offer their services to other clients or to the public?"),
    gettext_noop("The worker has other clients or offers services to the public."),
    gettext_noop("The worker works only for your organisation."),
    gettext_noop("Can the worker earn more by working more efficiently or managing their costs?"),
    gettext_noop("The worker can earn more by managing the work and costs."),
    gettext_noop("Managing the work doesn't change what the worker earns."),
    gettext_noop("Integration"),
    gettext_noop(
        "Is the work part of your organisation's business, or of the worker's own business? An employee's work is integrated into the employer's activities; a self-employed worker's work is part of their own business."
    ),
    gettext_noop("Is the work part of your organisation's regular, ongoing activities?"),
    gettext_noop("The work is part of your organisation's regular activities."),
    gettext_noop("The work is outside your organisation's regular activities."),
    gettext_noop(
        "Is the worker presented to customers as part of your team (uniform, company email, business cards)?"
    ),
    gettext_noop("The worker is presented as part of your team."),
    gettext_noop("The worker isn't presented as part of your team."),
    gettext_noop(
        "Does the worker do the work as part of their own business (own name, own customers)?"
    ),
    gettext_noop("The work is part of the worker's own business."),
    gettext_noop("The work isn't part of a business of the worker's own."),
)


def localise(text: str) -> str:
    """The text in the active language when it is a known message, else as written."""
    return gettext(text) if text else ""


def rationale_lines(items: list[dict[str, Any]]) -> list[str]:
    """The stored "why" list (``ClassificationAssessment.rationale``) as sentences."""
    lines: list[str] = []
    for item in items:
        kind = item.get("kind")
        if kind == "answer":
            lines.append(
                f"{localise(item.get('reason', ''))} ({localise(item.get('factor_title', ''))})"
            )
        elif kind == "not_sure":
            lines.append(
                str(RATIONALE_NOT_SURE % {"question": localise(item.get("question_text", ""))})
            )
        elif kind == "missing":
            lines.append(
                str(RATIONALE_MISSING % {"factor": localise(item.get("factor_title", ""))})
            )
    return lines


def guidance(quebec: bool = False, factor_set: Any = None) -> dict[str, Any]:
    """The copy block of the classification screens, in the active language."""
    block: dict[str, Any] = {
        "disclaimer": str(DISCLAIMER),
        "disclaimer_short": str(DISCLAIMER_SHORT),
        "suggestion_not_decision": str(SUGGESTION_NOT_DECISION),
        "incomplete": str(INCOMPLETE),
        "outcomes": {key: str(text) for key, text in OUTCOME_HELP.items()},
        "treatments": {key: str(text) for key, text in TREATMENT_COPY.items()},
        "ytd_kept": str(YTD_KEPT),
        "reassess": str(REASSESS),
        "evidence": str(EVIDENCE_HELP),
        "quebec": "",
    }
    if quebec and factor_set is not None:
        block["quebec"] = localise(factor_set.quebec_note)
    return block


def factor_set_copy(factor_set: Any, quebec: bool = False) -> dict[str, Any]:
    """The questionnaire of a factor set in the active language (Québec notes for QC workers)."""
    return {
        "name": localise(factor_set.name),
        "version": factor_set.version,
        "factors": [
            {
                "code": factor.code,
                "title": localise(factor.title),
                "guidance": localise(factor.guidance),
                "quebec_note": localise(factor.quebec_note) if quebec else "",
                "questions": [
                    {"code": q.code, "text": localise(q.text), "help": localise(q.help)}
                    for q in factor.questions.all()
                ],
            }
            for factor in factor_set.factors.prefetch_related("questions")
        ],
    }

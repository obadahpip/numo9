"""Who hears about a loan posting that needs a person (FN-03-T04, T09), and how (A-07).

``accountants(organisation)`` — the people who keep the books: the organisation's owners, admins
and accountant delegates, and the staff of practices actively assigned to it in an accountant role
(practice admin, accountant, reviewer — the advisers of A-05). ``alert(event, loan, params)``
sends a registered notification event (``numo9.notifications.events``) to them with a link to the
loan's Postings tab. Events: ``finance.loan.payment_held`` (a payment held by a lock date or a
closed period, FN-03-T04) and ``finance.loan.payment_overdue`` (FN-03-T09).
"""

from __future__ import annotations

from typing import Any

from .models import Loan

ORG_ROLES = ("owner", "admin", "accountant_delegate")
PRACTICE_ROLES = ("practice_admin", "accountant", "reviewer")


def accountants(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember, PracticeMember

    people = [
        member.user
        for member in OrganisationMember.objects.filter(
            organisation=organisation, role__in=ORG_ROLES
        )
        .select_related("user")
        .order_by("pk")
    ]
    people += [
        member.user
        for member in PracticeMember.objects.filter(
            role__in=PRACTICE_ROLES,
            practice__assignments__organisation=organisation,
            practice__assignments__active=True,
            suspended_at__isnull=True,
        )
        .select_related("user")
        .order_by("pk")
        .distinct()
    ]
    return list({person.pk: person for person in people}.values())


def postings_link(loan: Loan) -> str:
    return f"/o/{loan.organisation.public_id}/finance/loans/{loan.public_id}?tab=postings"


def alert(event: str, loan: Loan, params: dict[str, Any]) -> Any:
    """Tell the organisation's accountants about ``event`` on ``loan``."""
    from numo9.notifications.services import notify

    return notify(
        event,
        accountants(loan.organisation),
        organisation=loan.organisation,
        params={"loan": loan.label, **params},
        link=postings_link(loan),
    )

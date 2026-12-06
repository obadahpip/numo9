"""Shared helpers of the EFT tests (N-06)."""

from __future__ import annotations

from typing import Any

from numo9.eft.models import EFTOriginator
from numo9.eft.originators import save_originator
from numo9.tenancy.models import Organisation

#: A complete payroll originator (an RBC-style EFT service; values are made up).
ORIGINATOR_VALUES: dict[str, Any] = {
    "name": "RBC payroll",
    "purpose": "payroll",
    "institution": "003",
    "originator_id": "MPS0012345",
    "data_centre": "00310",
    "short_name": "MAPLE PINE",
    "long_name": "Maple & Pine Supply Co.",
    "return_institution": "003",
    "return_transit": "01234",
    "return_account": "5550001",
    "transaction_code": "200",
    "is_default": True,
}


def originator(org: Organisation, user: Any = None, **values: Any) -> EFTOriginator:
    return save_originator(org, {**ORIGINATOR_VALUES, **values}, user)


def bank(org: Organisation, name: str = "Operating chequing") -> Any:
    from numo9.banking.services import create_bank_account

    return create_bank_account(org, type="chequing", display_name=name, institution="RBC")


def verified_deposit(
    worker: Any, institution: str, transit: str, account: str, submitter: Any, reviewer: Any
) -> Any:
    """Bank details through the M-04-T07 flow: submitted with a void cheque, verified by someone
    else (the worker becomes direct deposit)."""
    from numo9.files.models import Document, DocumentStatus
    from numo9.people import direct_deposit
    from numo9.tenancy.context import org_context

    org = worker.organisation
    with org_context(org):
        cheque = Document.objects.create(
            organisation=org,
            file_key=f"org/void-cheque-{worker.pk}.pdf",
            name="void-cheque.pdf",
            mime="application/pdf",
            size=48_000,
            status=DocumentStatus.CLEAN,
        )
        row = direct_deposit.submit(
            worker, institution, transit, account, submitter, "hr", document=cheque
        )
        direct_deposit.verify(row, reviewer)
        worker.refresh_from_db()
        return worker


def posted_run(org: Organisation, team: dict[str, Any]) -> Any:
    """The N-02 approved run (Maya Chen and Omar Haddad) posted by Dana."""
    from numo9.payroll.posting import post
    from tests.payroll_run_helpers import approved_run

    return post(approved_run(org, team), team["dana"]).run


def line_of(run: Any, first_name: str) -> Any:
    from numo9.tenancy.context import org_context

    with org_context(run.organisation):
        return run.lines.select_related("worker").get(worker__legal_first_name=first_name)

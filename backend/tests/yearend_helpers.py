"""Shared fixtures for the year-end slip tests (N-08): an Ontario employer, workers, slip years."""

from __future__ import annotations

from typing import Any

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.yearend.models import Slip, SlipYear
from tests.hrdocs_helpers import employer

__all__ = [
    "LUC_T4",
    "MAYA_T4",
    "T4_DETAILS",
    "employer",
    "filing_org",
    "payroll_org",
    "posted_pay",
    "slip",
    "slip_year",
]


def slip_year(org: Organisation, tax_year: int = 2026, **fields: Any) -> SlipYear:
    with org_context(org):
        row = SlipYear(organisation=org, tax_year=tax_year, **fields)
        row.clean()
        row.save()
        return row


def slip(year: SlipYear, **fields: Any) -> Slip:
    with org_context(year.organisation):
        row = Slip(organisation=year.organisation, slip_year=year, **fields)
        row.save()
        return row


def issued(row: Slip, **fields: Any) -> Any:
    """The slip as issued to its worker (N-08-T18) — no PDF (self-service tests)."""
    from numo9.yearend.models import SlipIssue

    with org_context(row.organisation):
        return SlipIssue.objects.create(
            organisation=row.organisation,
            slip_year=row.slip_year,
            worker=row.worker,
            slip=row,
            slip_type=row.slip_type,
            report_type=row.report_type,
            province=row.province,
            boxes=dict(row.boxes),
            **fields,
        )


def filing_org(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    """An employer ready to file (N-08-T14+): settings + address, RP account 123456782RP0001,
    complete transmitter settings, a 2026 slip year (RZ account for T5), two Ontario / Québec
    employees with SINs, a contractor supplier with a BN and a T5 individual recipient."""
    from numo9.contacts.models import Address, Contact
    from numo9.tax.registrations import create_registration
    from numo9.yearend.models import T5Recipient, TransmitterSettings
    from tests.people_helpers import worker

    org = employer(name)
    create_registration(org, type="rp", number="123456782RP0001")
    with org_context(org):
        TransmitterSettings(
            organisation=org,
            transmitter_number="MM123456",
            transmitter_name="Maple & Pine Supply Co.",
            contact_name="Dana Lee",
            contact_phone="416 555 0100",
            contact_extension="12",
            contact_email="payroll@mapleandpine.ca",
        ).save()
        supplier = Contact.objects.create(
            organisation=org,
            display_name="Lakeview Design",
            legal_name="Lakeview Design Inc.",
            roles=["supplier"],
            tax_id="123456782RT0001",
            t4a_flag=True,
        )
        Address(
            organisation=org,
            contact=supplier,
            kind="billing",
            line1="12 Lake Rd",
            city="Kingston",
            province="ON",
            postal_code="K7L 1A1",
        ).save()
        investor = T5Recipient(
            organisation=org,
            recipient_type="1",
            last_name="Okafor",
            first_name="Ada",
            sin="193 456 787",
            address_line1="5 Elm St",
            city="Ottawa",
            province="ON",
            postal_code="K1A 0B1",
        )
        investor.save()
    year = slip_year(org, rz_account="123456782RZ0001")
    maya = worker(
        org,
        sin="046454286",
        employee_number="E-0001",
        address_line1="88 Queen St W",
        city="Toronto",
        province="ON",
        postal_code="M5H 2N2",
    )
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc.tremblay@mapleandpine.ca",
        province_of_employment="QC",
        sin="130692544",
        employee_number="E-0002",
        address_line1="1 Rue Sainte-Catherine",
        city="Montréal",
        province="QC",
        postal_code="H2X 1Z4",
    )
    return {
        "org": org,
        "year": year,
        "maya": maya,
        "luc": luc,
        "supplier": supplier,
        "investor": investor,
    }


#: Maya's 2026 T4 (Ontario): employment income, CPP / CPP2, EI, tax, insurable / pensionable,
#: union dues and other-information code 40 (taxable benefits).
MAYA_T4 = {
    "14": "68000.00",
    "16": "4034.10",
    "16A": "396.00",
    "18": "1077.48",
    "22": "11250.40",
    "24": "65700.00",
    "26": "68000.00",
    "44": "650.00",
    "40": "1200.00",
}
#: Luc's 2026 T4 (Québec): QPP / QPP2, EI at the Québec rate, PPIP.
LUC_T4 = {
    "14": "52000.00",
    "17": "3302.00",
    "17A": "120.00",
    "18": "686.40",
    "22": "4200.00",
    "24": "52000.00",
    "26": "52000.00",
    "55": "256.88",
    "56": "52000.00",
}
T4_DETAILS = {"employment_code": "", "dental_benefit_code": "1", "rpp_number": ""}


def posted_pay(
    org: Organisation,
    team: dict[str, Any],
    worker: Any,
    items: list[tuple[str, str, str]],
    pay_date: Any,
    *,
    province: str = "",
    run_type: str = "bonus",
) -> Any:
    """A one-line off-cycle run for ``worker`` paid ``pay_date`` with ``items`` = [(kind, code,
    amount)] (a code of an N-03 system type takes the type), the line's province of employment
    ``province`` (default: the worker's), calculated, submitted by Dana, approved by Omar and
    posted through the N-02 services (N-08-T05+)."""
    from decimal import Decimal

    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.models import PayItemType, PayRunItem, PayRunLine
    from numo9.payroll.posting import post
    from numo9.payroll.runs import calculate
    from tests.payroll_run_helpers import run

    pay_run = run(
        org, None, run_type=run_type, pay_date=pay_date, period_start=pay_date, period_end=pay_date
    )
    with org_context(org):
        types = {t.code: t for t in PayItemType.objects.filter(deleted_at__isnull=True)}
        row = PayRunLine(
            organisation=org,
            run=pay_run,
            worker=worker,
            province=province or worker.province_of_employment,
        )
        row.save()
        for sort, (kind, code, amount) in enumerate(items):
            PayRunItem(
                organisation=org,
                line=row,
                kind=kind,
                code=code,
                item_type=types.get(code) if kind not in ("statutory", "employer") else None,
                amount=Decimal(amount),
                sort=sort,
            ).save()
        row.recompute()
        row.save()
        pay_run.recompute_totals()
        pay_run.save()
    pay_run = calculate(pay_run, team["dana"])
    pay_run = submit_for_approval(pay_run, team["dana"])
    pay_run = approve(pay_run, team["omar"])
    return post(pay_run, team["dana"]).run


def payroll_org(name: str = "Maple & Pine Supply Co.") -> Organisation:
    """``chart_org`` (Ontario chart, gross wages → 6300) with the Québec liabilities (QPP, QPIP,
    Québec income tax) and other deductions payable mapped to 2230, so runs holding Québec items
    and deductions post (N-08-T05+)."""
    from numo9.ledger.models import Account
    from numo9.payroll.models import GLPurpose, PayrollGLMap
    from tests.payroll_run_helpers import chart_org

    org = chart_org(name)
    with org_context(org):
        liability = Account.objects.get(code="2230")
        for purpose in (
            GLPurpose.QPP_PAYABLE,
            GLPurpose.QPIP_PAYABLE,
            GLPurpose.QUEBEC_TAX_PAYABLE,
            GLPurpose.DEDUCTIONS_PAYABLE,
        ):
            PayrollGLMap(organisation=org, purpose=purpose, account=liability).save()
    return org

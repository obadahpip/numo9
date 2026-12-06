"""The end-to-end year-end fixture of tax year 2026 (N-08-T23): an Ontario employer with ten
employees in Ontario, Québec and British Columbia (benefits, maximum crossings), three contractors
and three T5 recipients — paid through the real services so that the slips, Summaries and XML of
the year come out of the same code a client uses.

``year_end_2026()`` builds, in order:

1. **the organisation** — "Maple & Pine Supply Co." (Ontario chart of accounts, legal name and
   mailing address, RP account 123456782RP0001, complete transmitter settings, a regular remitter
   profile from 1 January 2026, an operating bank account funded with 250,000.00), the payroll
   GL mapping (gross wages → 6300; QPP, QPIP, Québec tax and other deductions → 2230), the payroll
   team of the N-02 tests (Dana prepares, Omar approves — his pay-run limit raised to
   1,000,000.00), the N-03 system pay item types and the Québec **Health Services Fund** as data
   (employer contribution type ``hsf``, 1.65 % of Québec pay, no exemption);
2. **the 2026 payroll editions** (seeded T4127 January / July 2026) — activated **before** any pay,
   so every line is calculated by the N-04 statutory engine — and the late-December 2025 holidays
   (ON / QC / BC) the January statutory-holiday lookback reads (the seeded calendars start in
   2026);
3. **ten employees** on one monthly schedule (P = 12; period = the calendar month, paid on its
   last day or the business day before; salaries divisible by 12, so a year adds up to the
   salary), born 1975–1998, no TD1 on file (basic personal amounts):

   ====  ===================  ====  ==========  ==========================================  ======
   #     name                 prov  salary      pay items (per pay)                         pays
   ====  ===================  ====  ==========  ==========================================  ======
   1     Maya Chen            ON    120,000.00  group term life 50.00 (box 14 + code 40)    12
   2     Noah Martin          ON     81,000.00  automobile benefit 300.00 (14 + code 34)    12
   3     Priya Patel          ON     54,000.00  union dues 40.00 (box 44), RRSP 100.00      12
   4     Ben Carter           ON     30,000.00  — (hired 1 July 2026)                        6
   5     Luc Tremblay         QC     96,000.00  —                                           12
   6     Chloé Gagnon         QC     60,000.00  private health plan 30.00 (RL-1 only)       12
   7     Marc Roy             QC     45,000.00  —                                           12
   8     Aiden Lee            BC    108,000.00  taxable allowance 200.00 (14 + code 40)     12
   9     Sofia Rossi          BC     72,000.00  commission 500.00 (14 + code 42)            12
   10    Ravi Singh           BC     42,000.00  —                                           12
   ====  ===================  ====  ==========  ==========================================  ======

   Twelve regular monthly runs (January – December) are created from the schedule, calculated,
   submitted by Dana, approved by Omar and posted (N-02 services; the remittances follow each
   posting — ``refresh_all`` at the end, since tests don't run on-commit hooks);
4. **three contractors** (T4A, from bill payments — E-02 / E-06): Lakeview Design Inc. (a
   T4A-flagged supplier with a BN): 6,000.00 + 13 % HST billed and paid in full on 30 June 2026;
   Kai Nakamura (a worker classified contractor, N-11, whose contact is the supplier "Maple
   Hardware Ltd"): 3,500.00 paid on 15 September 2026; Northwind Consulting (T4A-flagged): 2,000.00
   billed, 1,000.00 paid on 30 November 2026 and 1,000.00 on 15 January 2027;
5. **three T5 recipients** (T5 worksheet payments): Ada Okafor (individual) — eligible dividends
   3,000.00 + 2,000.00; Northern Holdings Inc. (corporation, BN) — interest 420.00 + 80.00; Priya
   and Arun Nair (joint) — other than eligible dividends 250.00; plus the RZ account
   123456782RZ0001 on the slip year.

The expectations (``tests/test_yearend_e2e_fixture.py``) are documented there.
"""

from __future__ import annotations

import calendar
import datetime as dt
import io
from decimal import Decimal
from typing import Any

from django.core.management import call_command

from numo9.tenancy.context import org_context

D = Decimal
TAX_YEAR = 2026

#: (key, first, last, province, annual salary, hire date, date of birth, [(type code, amount)])
EMPLOYEES: tuple[tuple[str, str, str, str, str, dt.date, dt.date, list[tuple[str, str]]], ...] = (
    (
        "maya",
        "Maya",
        "Chen",
        "ON",
        "120000.00",
        dt.date(2024, 3, 4),
        dt.date(1985, 3, 15),
        [("group_term_life", "50.00")],
    ),
    (
        "noah",
        "Noah",
        "Martin",
        "ON",
        "81000.00",
        dt.date(2023, 9, 5),
        dt.date(1979, 6, 2),
        [("automobile", "300.00")],
    ),
    (
        "priya",
        "Priya",
        "Patel",
        "ON",
        "54000.00",
        dt.date(2025, 1, 6),
        dt.date(1992, 10, 21),
        [("union_dues", "40.00"), ("rrsp", "100.00")],
    ),
    ("ben", "Ben", "Carter", "ON", "30000.00", dt.date(2026, 7, 1), dt.date(1998, 1, 30), []),
    ("luc", "Luc", "Tremblay", "QC", "96000.00", dt.date(2022, 5, 2), dt.date(1981, 11, 2), []),
    (
        "chloe",
        "Chloé",
        "Gagnon",
        "QC",
        "60000.00",
        dt.date(2024, 2, 5),
        dt.date(1990, 4, 9),
        [("qc_private_health", "30.00")],
    ),
    ("marc", "Marc", "Roy", "QC", "45000.00", dt.date(2025, 8, 11), dt.date(1995, 7, 17), []),
    (
        "aiden",
        "Aiden",
        "Lee",
        "BC",
        "108000.00",
        dt.date(2021, 1, 4),
        dt.date(1975, 12, 1),
        [("allowance", "200.00")],
    ),
    (
        "sofia",
        "Sofia",
        "Rossi",
        "BC",
        "72000.00",
        dt.date(2023, 3, 6),
        dt.date(1988, 8, 8),
        [("commission", "500.00")],
    ),
    ("ravi", "Ravi", "Singh", "BC", "42000.00", dt.date(2025, 6, 2), dt.date(1996, 2, 14), []),
)
#: Valid test SINs (Luhn), one per employee in EMPLOYEES order.
SINS = (
    "046454286",
    "130692544",
    "193456787",
    "123456782",
    "287654321",
    "211111117",
    "222222226",
    "233333335",
    "244444444",
    "255555559",
)
ADDRESSES = {
    "ON": ("88 Queen St W", "Toronto", "M5H 2N2"),
    "QC": ("1 Rue Sainte-Catherine", "Montréal", "H2X 1Z4"),
    "BC": ("500 Granville St", "Vancouver", "V6C 1W6"),
}


def _organisation() -> dict[str, Any]:
    from numo9.ledger.models import Account
    from numo9.orgsettings.service import get_settings
    from numo9.payroll.models import GLPurpose, PayrollGLMap
    from numo9.rbac.models import ApprovalLimit
    from numo9.tax.registrations import create_registration
    from numo9.yearend.models import TransmitterSettings
    from tests.ap_aging_helpers import fund
    from tests.payment_helpers import payment_books
    from tests.payroll_item_helpers import system_types
    from tests.payroll_run_helpers import payroll_team
    from tests.remittance_helpers import hsf_type, profile

    books = payment_books("Maple & Pine Supply Co.")
    org = books["org"]
    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = "Maple & Pine Supply Co. Ltd."
        settings.mailing_line1 = "200 Bay St"
        settings.mailing_city = "Toronto"
        settings.mailing_province = "ON"
        settings.mailing_postal_code = "M5J 2J5"
        settings.save()
    fund(books, "250000.00", dt.date(2026, 1, 2))
    create_registration(org, type="rp", number="123456782RP0001")
    profile(org, "regular")
    team = payroll_team(org)
    with org_context(org):
        ApprovalLimit.objects.filter(user=team["omar"], doc_type="pay_run").update(
            max_amount=D("1000000")
        )
        TransmitterSettings(
            organisation=org,
            transmitter_number="MM123456",
            transmitter_name="Maple & Pine Supply Co.",
            contact_name="Dana Lee",
            contact_phone="416 555 0100",
            contact_email="payroll@mapleandpine.ca",
        ).save()
        PayrollGLMap(
            organisation=org,
            purpose=GLPurpose.GROSS_WAGES,
            account=Account.objects.get(code="6300"),
        ).save()
        liability = Account.objects.get(code="2230")
        for purpose in (
            GLPurpose.QPP_PAYABLE,
            GLPurpose.QPIP_PAYABLE,
            GLPurpose.QUEBEC_TAX_PAYABLE,
            GLPurpose.DEDUCTIONS_PAYABLE,
        ):
            PayrollGLMap(organisation=org, purpose=purpose, account=liability).save()
    system_types(org)
    hsf_type(org)
    return {"org": org, "books": books, "team": team}


#: The 2025 holidays a January 2026 stat-holiday lookback reads (seeded calendars start in 2026).
CALENDARS_2025: dict[str, tuple[tuple[str, str, dt.date], ...]] = {
    "ON": (
        ("christmas_day", "Christmas Day", dt.date(2025, 12, 25)),
        ("boxing_day", "Boxing Day", dt.date(2025, 12, 26)),
    ),
    "QC": (("christmas_day", "Christmas Day", dt.date(2025, 12, 25)),),
    "BC": (("christmas_day", "Christmas Day", dt.date(2025, 12, 25)),),
}


def _calendars_2025() -> None:
    from numo9.holidays.models import StatHoliday, StatHolidayCalendar

    for jurisdiction, holidays in CALENDARS_2025.items():
        calendar_row, _created = StatHolidayCalendar.objects.get_or_create(
            jurisdiction=jurisdiction,
            year=2025,
            defaults={"source": "N-08-T23 fixture (late-December 2025 holidays only)"},
        )
        for code, name, day in holidays:
            StatHoliday.objects.get_or_create(
                calendar=calendar_row,
                code=code,
                defaults={"name": name, "date": day, "observed_on": day},
            )


def _editions() -> None:
    from numo9.payroll import constants as constants_module
    from numo9.people import td1

    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def _employees(org: Any) -> tuple[Any, dict[str, Any]]:
    from numo9.payroll.models import PayFrequency
    from tests.payroll_item_helpers import assign
    from tests.payroll_run_helpers import schedule, worker_pay
    from tests.people_helpers import worker

    monthly = schedule(
        org,
        name="Monthly staff",
        frequency=PayFrequency.MONTHLY,
        anchor_date=dt.date(2026, 1, 1),
        pay_date_offset_days=0,
    )
    people: dict[str, Any] = {}
    for n, (key, first, last, province, salary, hired, born, items) in enumerate(EMPLOYEES):
        line1, city, postal = ADDRESSES[province]
        person = worker(
            org,
            legal_first_name=first,
            legal_last_name=last,
            email=f"{key}@mapleandpine.ca",
            province_of_employment=province,
            hire_date=hired,
            date_of_birth=born,
            sin=SINS[n],
            employee_number=f"E-{n + 1:04d}",
            status="active",
            address_line1=line1,
            city=city,
            province=province,
            postal_code=postal,
        )
        worker_pay(org, person, monthly, annual_salary=D(salary), effective_from=hired)
        for code, amount in items:
            assign(org, person, code, amount=amount)
        people[key] = person
    return monthly, people


def _payroll(org: Any, team: dict[str, Any], monthly: Any) -> list[Any]:
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.posting import post
    from numo9.payroll.runs import calculate
    from numo9.remittances.aggregation import refresh_all

    runs = []
    for month in range(1, 13):
        start = dt.date(TAX_YEAR, month, 1)
        end = dt.date(TAX_YEAR, month, calendar.monthrange(TAX_YEAR, month)[1])
        pay_run = create_regular_run(monthly, start, end, user=team["dana"])
        pay_run = calculate(pay_run, team["dana"])
        pay_run = submit_for_approval(pay_run, team["dana"])
        pay_run = approve(pay_run, team["omar"])
        runs.append(post(pay_run, team["dana"]).run)
    refresh_all(org)
    return runs


def _contractors(books: dict[str, Any]) -> dict[str, Any]:
    from numo9.contacts.models import Address
    from numo9.purchases.bill_posting import approve
    from tests.ap_aging_helpers import pay_bill
    from tests.bill_helpers import bill
    from tests.contact_helpers import contact
    from tests.people_helpers import worker

    org = books["org"]
    with org_context(org):
        lakeview = books["supplier"]
        lakeview.display_name = "Lakeview Design"
        lakeview.legal_name = "Lakeview Design Inc."
        lakeview.tax_id = "123456782RT0001"
        lakeview.t4a_flag = True
        lakeview.save()
        northwind = contact(
            org,
            "Northwind Consulting",
            roles=["supplier"],
            legal_name="Northwind Consulting Ltd.",
            tax_id="123456782RT0002",
            t4a_flag=True,
        )
        Address(
            organisation=org,
            contact=northwind,
            kind="billing",
            line1="9 Harbour St",
            city="Halifax",
            province="NS",
            postal_code="B3J 1A1",
            country="CA",
        ).save()
    books["northwind"] = northwind
    kai = worker(
        org,
        legal_first_name="Kai",
        legal_last_name="Nakamura",
        email="kai@nakamura.ca",
        type="contractor",
        contact=books["other"],
        sin="266666668",
        address_line1="12 Elm St",
        city="Ottawa",
        province="ON",
        postal_code="K1A 0B1",
    )

    def approved(lines: list[tuple[str, str]], number: str, day: dt.date, **kw: Any) -> Any:
        return approve(
            bill(books, lines, supplier_invoice_no=number, date=day, **kw), books["owner"]
        )

    design = approved([("1", "6000.00")], "LD-26", dt.date(2026, 6, 1), tax="purchase.ON.standard")
    pay_bill(books, design, dt.date(2026, 6, 30), "6780.00")
    fees = approved([("1", "3500.00")], "KN-9", dt.date(2026, 9, 1), supplier="other")
    pay_bill(books, fees, dt.date(2026, 9, 15), "3500.00")
    advice = approved([("1", "2000.00")], "NW-3", dt.date(2026, 11, 2), supplier="northwind")
    pay_bill(books, advice, dt.date(2026, 11, 30), "1000.00")
    pay_bill(books, advice, dt.date(2027, 1, 15), "1000.00")
    return {"lakeview": lakeview, "kai": kai, "northwind": northwind}


def _t5(org: Any) -> dict[str, Any]:
    from numo9.yearend.models import T5Payment, T5Recipient

    found: dict[str, Any] = {}
    with org_context(org):
        for key, values in (
            (
                "ada",
                {
                    "recipient_type": "1",
                    "last_name": "Okafor",
                    "first_name": "Ada",
                    "sin": "277777777",
                },
            ),
            (
                "northern",
                {
                    "recipient_type": "3",
                    "business_name": "Northern Holdings Inc.",
                    "bn": "123456782RC0001",
                },
            ),
            (
                "nair",
                {
                    "recipient_type": "2",
                    "last_name": "Nair",
                    "first_name": "Priya",
                    "second_holder": "Arun Nair",
                    "sin": "299999995",
                },
            ),
        ):
            row = T5Recipient(
                organisation=org,
                address_line1="5 Elm St",
                city="Ottawa",
                province="ON",
                postal_code="K1A 0B1",
                **values,
            )
            row.save()
            found[key] = row
        for key, kind, amount, day in (
            ("ada", "eligible_dividend", "3000.00", dt.date(2026, 3, 31)),
            ("ada", "eligible_dividend", "2000.00", dt.date(2026, 9, 30)),
            ("northern", "interest", "420.00", dt.date(2026, 12, 15)),
            ("northern", "interest", "80.00", dt.date(2026, 11, 30)),
            ("nair", "other_dividend", "250.00", dt.date(2026, 6, 30)),
        ):
            T5Payment(
                organisation=org,
                tax_year=day.year,
                date=day,
                kind=kind,
                amount=D(amount),
                recipient=found[key],
            ).save()
    return found


def year_end_2026() -> dict[str, Any]:
    """Build the fixture (module docstring); returns its pieces by name."""
    from tests.yearend_helpers import slip_year

    built = _organisation()
    org = built["org"]
    _editions()
    _calendars_2025()
    monthly, people = _employees(org)
    runs = _payroll(org, built["team"], monthly)
    contractors = _contractors(built["books"])
    recipients = _t5(org)
    year = slip_year(org, TAX_YEAR, rz_account="123456782RZ0001")
    return {
        **built,
        "schedule": monthly,
        "people": people,
        "runs": runs,
        "contractors": contractors,
        "recipients": recipients,
        "year": year,
    }

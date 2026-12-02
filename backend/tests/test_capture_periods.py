"""E-05-T13 — period / tax-year tagging from the document date.

Acceptance: the tag is set on the file — after a reading the document gets its period (YYYY-MM)
and tax year from the date printed. Also: the tax year follows the organisation's fiscal year end
(numbered by the year it ends in), tags a person set are kept after a reading, the confirmed date
wins on confirmation, no date leaves the tags alone, and changes are audited.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.capture.periods import period_of, tag, tax_year_of
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document, read_item

pytestmark = pytest.mark.django_db


def organisation(month: int = 12, day: int = 31) -> Organisation:
    made = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with org_context(made):
        settings = get_settings(made)
        settings.fye_month, settings.fye_day = month, day
        settings.save()
    return made


def test_period_and_tax_year() -> None:
    december = organisation()
    march = organisation(3, 31)
    with org_context(december):
        assert tax_year_of(december, dt.date(2026, 11, 14)) == 2026
    with org_context(march):
        assert tax_year_of(march, dt.date(2026, 11, 14)) == 2027
        assert tax_year_of(march, dt.date(2026, 3, 31)) == 2026
    assert period_of(dt.date(2026, 1, 5)) == "2026-01"


def test_tags_are_filled_and_never_overwrite_unless_confirmed() -> None:
    org = organisation(3, 31)
    with org_context(org):
        item = document(org)
        assert tag(item, dt.date(2026, 11, 14)) == ["period", "tax_year"]
        item.refresh_from_db()
        assert (item.period, item.tax_year) == ("2026-11", 2027)
        manual = document(org, "manual.pdf", period="2026-10", tax_year=2026)
        assert tag(manual, dt.date(2026, 11, 14)) == []
        assert tag(manual, dt.date(2026, 11, 14), force=True) == ["period", "tax_year"]
        assert tag(item, None) == []
        events = AuditEvent.objects.filter(action__startswith="files.document").count()
    assert events >= 2


@pytest.mark.usefixtures("s3")
def test_the_tag_is_set_on_the_file_after_reading(settings: Any) -> None:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    org = organisation()
    job = read_item(org, "Staples", "Date 14 novembre 2026", "TOTAL 56,50 $")
    with org_context(org):
        job.document.refresh_from_db()
        assert (job.document.period, job.document.tax_year) == ("2026-11", 2026)
    assert job.document_date == dt.date(2026, 11, 14) and job.currency == "CAD"


@pytest.mark.usefixtures("s3")
def test_the_confirmed_date_wins(settings: Any) -> None:
    from numo9.capture import services
    from tests.bill_helpers import bill_books

    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    books = bill_books()
    org = books["org"]
    job = read_item(org, "Cedar Supply Co.", "Date 2026-11-14", "Subtotal $10.00", "TOTAL $10.00")
    values = {
        "supplier": books["supplier"].public_id,
        "supplier_contact": books["supplier"],
        "date": dt.date(2026, 10, 30),
        "subtotal": "10.00",
        "total": "10.00",
        "fields": {"date": "2026-10-30"},
    }
    with org_context(org):
        services.confirm(job, "bill", values, books["owner"])
        job.document.refresh_from_db()
        corrected = job.fields.get(name="date").corrected
    assert job.document.period == "2026-10" and corrected is True

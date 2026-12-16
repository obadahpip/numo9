"""Y-03-T06 — the pay stub's employer contributions and YTD column per item for the app
(``/api/v1/me/employee/pay-stubs/<id>``): tie-out with the register line."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.run_models import PayItemKind, PayRunItem
from numo9.tenancy.context import org_context
from tests.test_mobile_me_employee import call
from tests.test_mobile_me_employee import t as t  # noqa: F401  (the shared fixture)

pytestmark = pytest.mark.django_db


def test_pay_stub_employer_contributions_and_ytd_column_tie_out(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        line = t["run"].lines.get(worker=t["maya"])
        items = list(PayRunItem.objects.filter(line=line))
    body = call(t["m_maya"], "get", f"/pay-stubs/{line.public_id}").json()
    employer = {i["code"]: i["amount"] for i in body["employer_contributions"]}
    assert employer == {i.code: f"{i.amount:.2f}" for i in items if i.kind == PayItemKind.EMPLOYER}
    assert employer["cpp_employer"] == "143.27" and employer["ei_employer"] == "59.68"
    by_code = body["year_to_date"]["by_code"]
    # one posted run this year: the YTD column equals this pay, item by item
    for item in items:
        assert by_code[item.kind][item.code] == f"{item.amount:.2f}", item.code
    assert by_code["statutory"] == body["year_to_date"]["statutory"]
    earnings = sum(Decimal(v) for v in by_code["earning"].values())
    assert f"{earnings:.2f}" == body["year_to_date"]["gross"] == body["gross"]
    # employer contributions are information: never in the employee's deductions
    assert not {i["code"] for i in body["deductions"]} & set(employer)

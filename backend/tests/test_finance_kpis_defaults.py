"""FN-05-T10 — finance KPI definitions and data sources (Formula Registry / KpiDataSource).

Acceptance: default KPI fixtures pass. Every finance KPI is registered (group finance, gated by
finance.reports.read, formula = a Numo9 default in the registry, bindings to catalogue sources);
each default formula on the fixture inputs (tests/fixtures/analytics/default_finance_kpis.yaml)
equals the hand-worked value, the n/a cases say why; end to end on the FN-03 loan fixture plus
20,000.00 of revenue, every source equals an independent ledger query (loan account, interest
account, the bank lines of the loan payments) and every KPI the formula of those figures.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.finance.fixtures import load_fixture
from numo9.finance.kpis import FEATURE, FINANCE, SOURCES
from numo9.finance.models import Loan
from numo9.formulas.evaluator import FormulaError
from numo9.formulas.services import evaluate_version, resolve
from numo9.kpis.evaluation import evaluate_period, rounded
from numo9.kpis.models import KpiDefinition
from numo9.kpis.registry import get_group
from numo9.kpis.sources import SOURCES as CATALOGUE
from numo9.kpis.sources import SourceContext
from numo9.ledger.balances import balances, totals
from numo9.ledger.models import Account, JournalLine, JournalType
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context

pytestmark = pytest.mark.django_db
D = Decimal
FIXTURE = yaml.safe_load(
    (Path(__file__).parent / "fixtures" / "analytics" / "default_finance_kpis.yaml").read_text(
        "utf-8"
    )
)
CASES = FIXTURE["formula_cases"]
Q1 = (dt.date(2027, 1, 1), dt.date(2027, 3, 31))


def test_group_definitions_and_sources_are_registered() -> None:
    group = get_group(FINANCE)
    assert group.feature == FEATURE == "finance.reports.read"
    assert group.section_codes() == ["leverage", "debt_service", "credit_terms"]
    rows = list(KpiDefinition.objects.filter(group=FINANCE).order_by("position"))
    assert [r.key.rsplit(".", 1)[1] for r in rows] == [
        "debt_to_equity", "current_portion_ratio_pct", "average_cost_of_debt_pct", "dscr",
        "interest_coverage", "discounts_captured_pct", "forgone_discount_cost_pct",
    ]  # fmt: skip
    assert {case["kpi"] for case in CASES} == {r.key.rsplit(".", 1)[1] for r in rows}
    for row in rows:
        assert row.is_default and row.formula_key == row.key
        formula = resolve(row.formula_key)
        assert formula is not None and formula.is_default and formula.status == "approved"
        assert set(row.bindings.values()) <= set(CATALOGUE)
    assert {s.code for s in SOURCES} <= set(CATALOGUE)


@pytest.mark.parametrize("case", CASES, ids=[f"{c['kpi']}-{i}" for i, c in enumerate(CASES)])
def test_default_formula_case(case: dict[str, Any]) -> None:
    definition = KpiDefinition.objects.get(key=f"kpi.finance.{case['kpi']}")
    formula = resolve(definition.formula_key)
    assert formula is not None and formula.is_default
    if "na" in case:
        with pytest.raises(FormulaError) as refused:
            evaluate_version(formula, case["inputs"])
        assert refused.value.code in ("formulas.division_by_zero", "formulas.domain")
        return
    value = evaluate_version(formula, case["inputs"]).value
    assert rounded(value, definition.decimals) == D(case["expected"])


def _books() -> Any:
    org = load_fixture()
    with org_context(org):
        bank = Account.objects.get(code="1010")
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
        assert revenue is not None
        post_journal(
            JournalSpec(
                date=dt.date(2027, 2, 15),
                narration="Sales",
                lines=[
                    LineSpec(bank, debit=D("20000.00")),
                    LineSpec(revenue, credit=D("20000.00")),
                ],
            ),
            organisation=org,
            user=None,
        )
    return org


def test_sources_and_kpis_end_to_end() -> None:
    org = _books()
    start, end = Q1
    with org_context(org):
        loan = Loan.objects.get()
        debt = {
            day: -balances("accounting", as_of=day, accounts=[loan.loan_account_id]).get(
                loan.loan_account_id, D("0")
            )
            for day in (start - dt.timedelta(days=1), end)
        }
        (debit, credit) = totals(
            "accounting", date_from=start, as_of=end, accounts=[loan.interest_account_id]
        )[loan.interest_account_id]
        (to_date_debit, to_date_credit) = totals(
            "accounting", as_of=end, accounts=[loan.interest_account_id]
        )[loan.interest_account_id]
        cash = sum(
            (
                line.credit
                for line in JournalLine.objects.filter(
                    entry__type=JournalType.LOAN_PAYMENT,
                    entry__status="posted",
                    entry__date__gte=start,
                    entry__date__lte=end,
                    account_id=loan.bank_account_id,
                )
            ),
            D("0"),
        )
    interest = debit - credit
    ctx = SourceContext(org, start, end)
    value: dict[str, Decimal] = {}
    for code in (
        "total_debt",
        "average_debt",
        "equity",
        "interest_expense",
        "ebitda",
        "debt_service",
        "current_debt",
        "discounts_captured",
        "discounts_available",
    ):
        found = ctx.value(code).value
        assert found is not None, code
        value[code] = found  # fmt: skip
    assert value["total_debt"] == debt[end] == D("32976.83")
    assert value["average_debt"] == (debt[start - dt.timedelta(days=1)] + debt[end]) / 2
    assert value["interest_expense"] == interest > 0
    assert value["equity"] == D("20000.00") - (to_date_debit - to_date_credit)
    assert value["ebitda"] == D("20000.00")  # net income + interest; no taxes, no amortization
    assert value["debt_service"] == cash > 0  # payments 2–4 out of the bank
    assert value["discounts_captured"] == value["discounts_available"] == D("0.00")
    missed = ctx.value("missed_discount_rate")
    assert missed.value is None and missed.reason == "finance.no_missed_discounts"

    body = evaluate_period(org, FINANCE, start, end, use_cache=False)
    got = {k.rsplit(".", 1)[1]: v for k, v in body["kpis"].items()}

    def expect(raw: Decimal, decimals: int) -> str:
        return str(rounded(raw, decimals))

    assert got["debt_to_equity"]["value"] == expect(value["total_debt"] / value["equity"], 2)
    assert got["current_portion_ratio_pct"]["value"] == expect(
        value["current_debt"] / value["total_debt"] * 100, 1
    )
    assert got["average_cost_of_debt_pct"]["value"] == expect(
        value["interest_expense"] / value["average_debt"] * 365 / 90 * 100, 2
    )
    assert got["dscr"]["value"] == expect(value["ebitda"] / value["debt_service"], 2)
    assert got["interest_coverage"]["value"] == expect(
        value["ebitda"] / value["interest_expense"], 1
    )
    assert got["discounts_captured_pct"]["value"] is None
    assert got["discounts_captured_pct"]["reason"] == "kpis.no_data"
    assert got["forgone_discount_cost_pct"]["reason"] == "finance.no_missed_discounts"

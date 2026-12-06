"""Automobile standby charge and operating expense benefit (N-03-T09), the CRA method (T4130):

    benefit = standby charge + operating expense benefit − the employee's reimbursements

Every rate is a figure of the payroll edition in force on the pay date (``MiscConstant`` codes
``auto_*``, N-12): ``rates_for(pay_date)``; a missing figure stops the calculation with its name
(``payroll.automobile.rate_missing``) — never a built-in number.

``calculate(inputs, rates)`` → ``AutomobileResult`` with every step (the calculator modal shows
them, N-03-T14):

1. **30-day periods** = days available ÷ ``auto_period_days``, rounded to the nearest whole
   number when more than one (an exact half rounds down: 135 days → 4.50 → 4; 140 → 4.67 → 5;
   20 → 0.67 is kept);
2. **standby charge** — owned: ``auto_standby_rate`` (``auto_standby_rate_sales`` for an
   employee mainly selling or leasing automobiles) × cost (taxes included) × periods; leased:
   lease cost for the days available × ``auto_lease_numerator`` ÷ ``auto_lease_denominator``;
3. **reduced standby charge** — when business use is above ``auto_business_use_threshold`` and
   personal kilometres are at most ``auto_reduced_km_per_period`` × periods: × personal km ÷
   (``auto_reduced_km_per_period`` × periods); less the employee's reimbursements for the use;
4. **operating expense benefit** — personal km × ``auto_operating_rate`` (``…_sales``), or,
   when the employee chose it in writing and business use is above the threshold,
   ``auto_operating_election`` × the (reduced) standby charge before reimbursements; nothing
   when the employee reimbursed all personal operating costs; less partial reimbursements;
5. **total**, and the amount **per pay** (÷ pay periods a year) the pay item uses.

Money is rounded to the cent, half up, at each step shown. ``FORMULAS["automobile"]`` (the
pay-item calculation, N-03-T07) works out the per-pay amount from the pay item's ``inputs`` and
the run's pay date and schedule; a pay item without inputs uses its stored amount.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

CENT = Decimal("0.01")
ZERO = Decimal("0")

#: The edition figures the calculator needs.
RATE_CODES: tuple[str, ...] = (
    "auto_standby_rate",
    "auto_standby_rate_sales",
    "auto_lease_numerator",
    "auto_lease_denominator",
    "auto_period_days",
    "auto_reduced_km_per_period",
    "auto_business_use_threshold",
    "auto_operating_rate",
    "auto_operating_rate_sales",
    "auto_operating_election",
)


class AutomobileError(ValidationError):
    """A refused automobile calculation (``payroll.automobile.…``)."""


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _fmt(value: Decimal) -> str:
    return f"{value:,.2f}"


def _n(value: Decimal) -> str:
    """A figure without trailing zeros (0.02 × 100 → "2", 1667 → "1,667")."""
    text = format(Decimal(value).normalize(), ",f")
    return text


@dataclass(frozen=True)
class AutomobileRates:
    edition: str
    values: dict[str, Decimal]

    def __getitem__(self, code: str) -> Decimal:
        return self.values[code]


def rates_for(pay_date: dt.date) -> AutomobileRates:
    """The ``auto_*`` figures of the edition in force on ``pay_date``."""
    from .models import MiscConstant
    from .resolver import edition_for

    edition = edition_for("FED", pay_date)
    found = {
        row.code: Decimal(row.value)
        for row in MiscConstant.objects.filter(edition=edition, code__in=RATE_CODES)
    }
    missing = [code for code in RATE_CODES if code not in found]
    if missing:
        raise AutomobileError(
            _(
                "The payroll edition %(edition)s has no %(code)s, so the automobile benefit "
                "can't be worked out. Ask the Platform Owner to load it (payroll tables)."
            ),
            code="payroll.automobile.rate_missing",
            params={"edition": edition.name, "code": missing[0]},
        )
    if found["auto_lease_denominator"] <= 0 or found["auto_period_days"] <= 0:
        raise AutomobileError(
            _("The payroll edition %(edition)s has an automobile figure of zero."),
            code="payroll.automobile.rate_zero",
            params={"edition": edition.name},
        )
    return AutomobileRates(edition.name, found)


@dataclass(frozen=True)
class AutomobileInputs:
    ownership: str = "owned"  # or "leased"
    cost: Decimal = ZERO  # owned: cost including GST/HST and PST
    lease_cost: Decimal = ZERO  # leased: lease cost for the days available (no insurance)
    days_available: int = 0
    personal_km: Decimal = ZERO
    total_km: Decimal = ZERO
    salesperson: bool = False
    elect_half: bool = False  # the 50 % operating method, chosen in writing
    reimbursed_standby: Decimal = ZERO
    reimbursed_operating: Decimal = ZERO
    reimbursed_all_operating: bool = False
    periods_per_year: int | None = None  # spread the total over the pay periods

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AutomobileInputs:
        """From the pay item's ``inputs`` / the API (strings or numbers); refuses bad values."""

        def number(key: str) -> Decimal:
            raw = data.get(key)
            if raw in (None, ""):
                return ZERO
            try:
                value = Decimal(str(raw).replace(",", "").strip())
            except InvalidOperation:
                raise _bad(key) from None
            if value < 0 or not value.is_finite():
                raise _bad(key)
            return value

        ownership = str(data.get("ownership") or "owned")
        if ownership not in ("owned", "leased"):
            raise _bad("ownership")
        days = number("days_available")
        if days != days.to_integral_value() or days > 366:
            raise _bad("days_available")
        periods = data.get("periods_per_year")
        return cls(
            ownership=ownership,
            cost=number("cost"),
            lease_cost=number("lease_cost"),
            days_available=int(days),
            personal_km=number("personal_km"),
            total_km=number("total_km"),
            salesperson=bool(data.get("salesperson")),
            elect_half=bool(data.get("elect_half")),
            reimbursed_standby=number("reimbursed_standby"),
            reimbursed_operating=number("reimbursed_operating"),
            reimbursed_all_operating=bool(data.get("reimbursed_all_operating")),
            periods_per_year=int(periods) if periods not in (None, "") else None,
        )


def _bad(field_name: str) -> AutomobileError:
    return AutomobileError(
        {
            field_name: [
                ValidationError(
                    _("Enter a valid value (a number of zero or more)."),
                    code="payroll.automobile.input",
                )
            ]
        }
    )


@dataclass
class AutomobileResult:
    periods: Decimal
    standby: Decimal
    reduced: bool
    standby_after_reduction: Decimal
    standby_net: Decimal
    operating: Decimal
    operating_method: str
    operating_net: Decimal
    total: Decimal
    per_pay: Decimal | None
    business_use: Decimal | None
    edition: str
    steps: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        def s(value: Decimal | None) -> str | None:
            return None if value is None else f"{value}"

        return {
            "periods": s(self.periods),
            "standby": s(self.standby),
            "reduced": self.reduced,
            "standby_after_reduction": s(self.standby_after_reduction),
            "standby_net": s(self.standby_net),
            "operating": s(self.operating),
            "operating_method": self.operating_method,
            "operating_net": s(self.operating_net),
            "total": s(self.total),
            "per_pay": s(self.per_pay),
            "business_use": s(self.business_use),
            "edition": self.edition,
            "steps": self.steps,
        }


def thirty_day_periods(days: int, period_days: Decimal) -> Decimal:
    """Days ÷ the period length, rounded to the nearest whole number above one (½ down)."""
    raw = Decimal(days) / period_days
    if raw > 1:
        return raw.quantize(Decimal("1"), rounding=ROUND_HALF_DOWN)
    return raw.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate(inputs: AutomobileInputs, rates: AutomobileRates) -> AutomobileResult:
    """The benefit for the period described by ``inputs`` (module docstring)."""
    steps: list[dict[str, str]] = []

    def step(key: str, label: str, working: str, value: str) -> None:
        steps.append({"key": key, "label": label, "working": working, "value": value})

    per_km = rates["auto_reduced_km_per_period"]
    periods = thirty_day_periods(inputs.days_available, rates["auto_period_days"])
    step(
        "periods",
        _("30-day periods"),
        f"{inputs.days_available} ÷ {_n(rates['auto_period_days'])}",
        f"{_n(periods)}",
    )
    if inputs.ownership == "leased":
        numerator, denominator = rates["auto_lease_numerator"], rates["auto_lease_denominator"]
        standby = money(inputs.lease_cost * numerator / denominator)
        working = f"{_fmt(inputs.lease_cost)} × {_n(numerator)} ÷ {_n(denominator)}"
    else:
        rate = rates["auto_standby_rate_sales" if inputs.salesperson else "auto_standby_rate"]
        standby = money(rate * inputs.cost * periods)
        working = f"{_n(rate * 100)} % × {_fmt(inputs.cost)} × {_n(periods)}"
    step("standby", _("Standby charge"), working, _fmt(standby))

    business_use: Decimal | None = None
    if inputs.total_km > 0:
        personal = min(inputs.personal_km, inputs.total_km)
        business_use = (inputs.total_km - personal) / inputs.total_km
    over_threshold = (
        business_use is not None and business_use > rates["auto_business_use_threshold"]
    )
    allowance = per_km * periods
    reduced = bool(over_threshold and inputs.personal_km <= allowance and allowance > 0)
    after = standby
    if reduced:
        after = money(standby * inputs.personal_km / allowance)
        step(
            "reduced",
            _("Reduced standby charge"),
            f"{_fmt(standby)} × {_n(inputs.personal_km)} ÷ {_n(allowance)}",
            _fmt(after),
        )
    standby_net = max(ZERO, after - inputs.reimbursed_standby)
    step(
        "standby_reimbursed", _("Less reimbursed for the use"), "", _fmt(inputs.reimbursed_standby)
    )

    if inputs.reimbursed_all_operating:
        operating, method, working = ZERO, "reimbursed", _("all personal costs reimbursed")
    elif inputs.elect_half and over_threshold and after > 0:
        share = rates["auto_operating_election"]
        operating, method = money(after * share), "election"
        working = f"{_fmt(after)} × {_n(share * 100)} %"
    else:
        op_rate = rates[
            "auto_operating_rate_sales" if inputs.salesperson else "auto_operating_rate"
        ]
        operating, method = money(inputs.personal_km * op_rate), "per_km"
        working = f"{_n(inputs.personal_km)} km × {_n(op_rate)}"
    step("operating", _("Operating expense benefit"), working, _fmt(operating))
    operating_net = max(ZERO, operating - inputs.reimbursed_operating)
    step(
        "operating_reimbursed",
        _("Less reimbursed operating costs"),
        "",
        _fmt(inputs.reimbursed_operating),
    )
    total = money(standby_net + operating_net)
    step("total", _("Automobile benefit"), "", _fmt(total))
    per_pay: Decimal | None = None
    if inputs.periods_per_year:
        per_pay = money(total / Decimal(inputs.periods_per_year))
        step("per_pay", _("Per pay"), f"{_fmt(total)} ÷ {inputs.periods_per_year}", _fmt(per_pay))
    return AutomobileResult(
        periods=periods,
        standby=standby,
        reduced=reduced,
        standby_after_reduction=after,
        standby_net=money(standby_net),
        operating=operating,
        operating_method=method,
        operating_net=money(operating_net),
        total=total,
        per_pay=per_pay,
        business_use=None if business_use is None else business_use.quantize(Decimal("0.0001")),
        edition=rates.edition,
        steps=steps,
    )


def automobile_formula(context: Any) -> Any:
    """``FORMULAS["automobile"]``: the per-pay benefit from the pay item's inputs."""
    from .items import ItemValues

    row = context.assignment
    if row is None or not row.inputs:
        if row is not None and row.amount is not None:
            return ItemValues(amount=money(Decimal(row.amount)))
        return None
    data = dict(row.inputs)
    schedule = context.run.schedule
    if schedule is not None:
        data["periods_per_year"] = schedule.periods_per_year
    result = calculate(AutomobileInputs.from_dict(data), rates_for(context.run.pay_date))
    amount = result.per_pay if result.per_pay is not None else result.total
    return ItemValues(amount=amount, detail=result.as_dict())

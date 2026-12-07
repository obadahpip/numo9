"""Fixed-asset mapper (T-01-T23): Xero's register → I-01 assets with a CCA class suggestion.

For every asset row:

- **book** — cost, in-service date (Xero's depreciation start, else the purchase date), opening
  accumulated depreciation, the method (Xero's straight line → straight-line; diminishing value
  → declining balance with its rate; no depreciation kept as such) and the accounts through the
  chart mapping (T-01-T15 / T16);
- **CCA class** (tax book, I-03) from keywords of the name, type and description and, failing
  them, the asset account's name: furniture, fixtures, shelving, equipment → Class 8 (20 %);
  computers → Class 50 (55 %); application software → Class 12 (100 %); vans, trucks and other
  vehicles → Class 10 (30 %); passenger cars → Class 10 up to the prescribed cost limit of the
  year they were bought, **Class 10.1** above it (capital cost capped at the limit); buildings →
  Class 1; leasehold improvements → Class 13; goodwill and licences → Class 14.1; land → none
  (not depreciable). Classes and rates come from the I-03 table (``cca_classes_ca.json``), the
  version in force on the in-service date; each suggestion carries its reason;
- **UCC opening** — entered by the person from the last T2 Schedule 8, or derived as capital cost
  less the opening accumulated depreciation (flagged "derived");
- **register vs chart** — the register's cost per asset account against the account's balance in
  the chart; differences are listed (``reconcile``).
"""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.assets.cca import load_cca_seed

from ..decisions import propose
from ..models import DecisionKind, ExportType, ImportBatch
from .base import parsed_rows
from .coa import AccountMapping

ZERO = Decimal("0")

#: (pattern, class) in order: the first that matches wins.
KEYWORD_CLASSES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(land)\b", re.I), ""),
    (re.compile(r"\b(electric|zero.emission|ev)\b.*\b(car|sedan|suv)\b", re.I), "54"),
    (re.compile(r"\b(car|sedan|suv|passenger|executive vehicle|automobile)\b", re.I), "10/10.1"),
    (re.compile(r"\b(van|truck|trailer|vehicle|forklift|tractor)s?\b", re.I), "10"),
    (re.compile(r"\b(laptop|computer|server|desktop|tablet|monitor|printer|pos)\b", re.I), "50"),
    (re.compile(r"\b(software|licen[cs]e|application)\b", re.I), "12"),
    (re.compile(r"\b(leasehold)\b", re.I), "13"),
    (re.compile(r"\b(building|warehouse|office building)\b", re.I), "1"),
    (re.compile(r"\b(goodwill|customer list|franchise)\b", re.I), "14.1"),
    (re.compile(r"\b(parking lot|paving|road)\b", re.I), "17"),
    (
        re.compile(
            r"\b(furniture|fixtures?|shelving|desks?|chairs?|equipment|machinery|tools?)\b", re.I
        ),
        "8",
    ),
)

METHODS: dict[str, str] = {
    "straight_line": "sl",
    "diminishing_100": "db",
    "diminishing_150": "db",
    "diminishing_200": "db",
    "full_depreciation": "sl",
    "none": "",
}


def cca_row(class_no: str, day: dt.date) -> dict[str, Any] | None:
    for row in load_cca_seed()["classes"]:
        if row["class_no"] != class_no:
            continue
        start = dt.date.fromisoformat(row["effective_from"])
        end = dt.date.fromisoformat(row["effective_to"]) if row["effective_to"] else None
        if start <= day and (end is None or day <= end):
            return dict(row)
    return None


@dataclass
class AssetProposal:
    number: str
    name: str
    cost: str
    in_service: str
    accumulated: str
    method: str
    rate: str
    life_years: str
    asset_account: str
    accumulated_account: str
    expense_account: str
    cca_class: str
    cca_rate: str
    capital_cost: str
    ucc_opening: str
    ucc_derived: bool
    status: str
    reasons: list[str] = field(default_factory=list)

    def as_suggestion(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("reasons")
        return data


def suggest_class(text: str, account_name: str = "") -> str:
    for source in (text, account_name):
        for pattern, class_no in KEYWORD_CLASSES:
            if pattern.search(source):
                return class_no
    return "8"


def map_asset(row: Mapping[str, Any], mappings: list[AccountMapping]) -> AssetProposal:
    by_xero = {m.xero_code: m for m in mappings}
    account = by_xero.get(str(row.get("account_code") or ""))
    cost = Decimal(str(row.get("purchase_price") or "0"))
    accumulated = Decimal(str(row.get("opening_accumulated") or "0"))
    start = row.get("depreciation_start") or row.get("purchase_date")
    day = dt.date.fromisoformat(str(start)) if start else dt.date.today()
    words = " ".join(str(row.get(k) or "") for k in ("name", "asset_type", "description"))
    class_no = suggest_class(words, account.name if account else "")
    reasons: list[str] = []
    capital_cost = cost
    if class_no == "10/10.1":
        limit_row = cca_row("10.1", day)
        limit = Decimal(str(limit_row["cost_cap"])) if limit_row and limit_row["cost_cap"] else None
        if limit is not None and cost > limit:
            class_no, capital_cost = "10.1", limit
            reasons.append(
                _(
                    "A passenger vehicle costing %(cost)s, above the %(limit)s prescribed limit of "
                    "%(year)s: Class 10.1, capital cost capped at the limit."
                )
                % {"cost": format(cost, "f"), "limit": format(limit, "f"), "year": day.year}
            )
        else:
            class_no = "10"
            reasons.append(_("A passenger vehicle within the prescribed cost limit: Class 10."))
    cca = cca_row(class_no, day) if class_no else None
    if class_no and class_no not in ("10", "10.1"):
        reasons.append(
            _("“%(words)s” reads as Class %(class)s (%(rate)s %%).")
            % {
                "words": str(row.get("name")),
                "class": class_no,
                "rate": cca["rate"] if cca else "?",
            }
        )
    if not class_no:
        reasons.append(_("Land isn't depreciable: no CCA class."))
    ucc = max(capital_cost - accumulated, ZERO) if class_no else ZERO
    reasons.append(
        _(
            "UCC opening derived as capital cost less opening accumulated depreciation: enter the "
            "figure from the last T2 Schedule 8 if it differs."
        )
    )
    method = METHODS.get(str(row.get("method") or ""), "")
    return AssetProposal(
        number=str(row.get("number")),
        name=str(row.get("name")),
        cost=format(cost, "f"),
        in_service=day.isoformat(),
        accumulated=format(accumulated, "f"),
        method=method,
        rate=str(row.get("rate") or ""),
        life_years=str(row.get("effective_life") or ""),
        asset_account=account.code if account else "",
        accumulated_account=(
            by_xero[str(row["accumulated_account"])].code
            if str(row.get("accumulated_account") or "") in by_xero
            else ""
        ),
        expense_account=(
            by_xero[str(row["expense_account"])].code
            if str(row.get("expense_account") or "") in by_xero
            else ""
        ),
        cca_class=class_no,
        cca_rate=str(cca["rate"]) if cca and cca["rate"] else "",
        capital_cost=format(capital_cost, "f"),
        ucc_opening=format(ucc, "f"),
        ucc_derived=True,
        status=str(row.get("status") or "registered"),
        reasons=reasons,
    )


@dataclass(frozen=True)
class RegisterDifference:
    account: str
    register: Decimal
    chart: Decimal

    @property
    def difference(self) -> Decimal:
        return self.register - self.chart


def reconcile(
    proposals: Iterable[AssetProposal], mappings: Iterable[AccountMapping]
) -> tuple[Decimal, Decimal, list[RegisterDifference]]:
    """(register cost total, chart fixed-asset balance total, differences per account)."""
    register: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for p in proposals:
        register[p.asset_account] += Decimal(p.cost)
    chart = {
        m.code: Decimal(m.balance)
        for m in mappings
        if m.subtype in ("fixed_asset", "intangible") or m.code in register
    }
    accounts = sorted(set(register) | {c for c, v in chart.items() if v})
    differences = [
        RegisterDifference(a, register.get(a, ZERO), chart.get(a, ZERO))
        for a in accounts
        if register.get(a, ZERO) != chart.get(a, ZERO)
    ]
    return sum(register.values(), ZERO), sum(chart.values(), ZERO), differences


def propose_assets(
    batch: ImportBatch, mappings: list[AccountMapping]
) -> tuple[list[AssetProposal], list[RegisterDifference]]:
    proposals = [map_asset(row, mappings) for row in parsed_rows(batch, ExportType.FIXED_ASSETS)]
    for p in proposals:
        propose(batch, DecisionKind.ASSET, p.number, p.as_suggestion(), " ".join(p.reasons))
    _register, _chart, differences = reconcile(proposals, mappings)
    return proposals, differences

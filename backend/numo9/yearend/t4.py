"""T4 aggregator (N-08-T05): the T4 boxes of every employee from the posted payroll of the tax
year and the N-03 box mapping — **one slip per worker per province of employment**.

**Which pay** — every pay-run line of a run that has its payroll journal (posted or paid) and a
**pay date** in the tax year (CRA: employment income is reported for the year it is paid). As for
the RL-1 export (N-08-T16), reversal runs are left out together with the voided run they negate
(their copied lines carry neither item types nor bases); a correction run's signed amounts add
in. The province of employment is the line's snapshot (``PayRunLine.province``, N-02), else the
province the TD1 helper resolves for the pay date (``statutory.inputs.province_of``). A line of a
worker whose payroll treatment on the pay date is a T4A (N-11 contractor) is never on a T4.

**Which box** — per pay-run item (``item_boxes``):

- an item of an N-03 pay item type — or, for an item without one, the organisation's type of the
  same code (as ``numo9.payroll.treatment`` does) — goes where the type's mapping says
  (``numo9.payroll.box_codes.reporting_of``: its T4 box, its other-information code **and** the
  box that code is included in — code 40 group term life adds to box 14 and to code 40); a type
  marked ``not_reported`` adds nothing;
- without any type: an earning goes to box 14; a taxable benefit to box 14 and code 40 (other
  taxable allowances and benefits — the CRA's catch-all); deductions, reimbursements and employer
  items add nothing;
- the statutory deductions of N-04 by code (``STATUTORY_BOXES``): CPP 16, CPP2 16A, QPP 17,
  QPP2 17A, EI 18 (Québec employees too — EI is federal), QPIP 55, federal and provincial tax 22.
  Québec income tax (``quebec_tax``) is reported on the RL-1, never on the T4;
- the earnings boxes come from the lines' recorded bases (``PayRunLine.bases``, N-03-T08): box 24
  EI insurable earnings (unless EI-exempt), box 26 CPP/QPP pensionable earnings (unless
  CPP/QPP-exempt) and, in Québec, box 56 PPIP insurable earnings — each **capped at the year's
  maximum from the edition** (MIE, YMPE, QPIP maximum insurable earnings: ``constants_for`` on
  31 December of the tax year for the province; without an edition the boxes stay uncapped and
  the draft says so). The uncapped totals are kept on the draft for the review (N-08-T07).

The employer's CPP / CPP2 / EI (and Québec QPP / QPIP) of the same lines are summed per draft for
the T4 Summary (N-08-T08); they are not slip boxes.

Box 28 exemptions (``details``): ``exempt_ei`` when the worker's statutory record says EI-exempt
(``inputs.record_for``) or the treatment withholds no EI; ``exempt_cpp_qpp`` when no month of the
year is pensionable (age window / election / disability, ``inputs.pension_status``) or the
treatment withholds none; ``exempt_ppip`` — Québec, EI-exempt and no QPIP deducted. Fields a
person enters on the slip (box 29 employment code, box 45 dental benefits code, box 50 RPP
number) are kept when the slip is rebuilt.

Amounts are summed unrounded per slip and box and rounded half-up to the cent at the end; a
negative total (corrections exceeding the year's pay) is left out and named in ``warnings``; a
slip whose boxes are all zero is not issued. Every slip lists its sources (run, pay date, the
line's boxes).

``build_t4_slips(slip_year)`` writes the drafts as original T4 slips of an **open** slip year —
the year-end hub's ``BUILDERS["t4"]`` — exactly like the T4A builder: the current original of a
worker and province is updated, a new one created, one that no longer qualifies soft-deleted.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import ReportType, Slip, SlipType, SlipYear, SlipYearStatus, YearendError

ZERO = Decimal("0")
QUEBEC = "QC"

#: Statutory item codes (N-04) → T4 box. ``quebec_tax`` goes to the RL-1 only.
STATUTORY_BOXES: dict[str, str] = {
    "cpp": "16",
    "cpp2": "16A",
    "qpp": "17",
    "qpp2": "17A",
    "ei": "18",
    "qpip": "55",
    "income_tax": "22",
    "federal_tax": "22",
    "provincial_tax": "22",
}
#: Employer statutory codes → the T4 Summary key (``employer_cpp`` …; Québec keys are kept for
#: the RL-1 Summary and never written to the T4 Summary).
EMPLOYER_KEYS: dict[str, str] = {
    "cpp_employer": "employer_cpp",
    "cpp2_employer": "employer_cpp2",
    "ei_employer": "employer_ei",
    "qpp_employer": "employer_qpp",
    "qpp2_employer": "employer_qpp2",
    "qpip_employer": "employer_qpip",
}
#: Boxes of the T4 that are not amounts (province, SIN, exemptions, codes, numbers).
NON_AMOUNT_BOXES: frozenset[str] = frozenset({"10", "12", "28", "29", "45", "50", "54"})
#: Slip fields a person enters; kept when the slip is rebuilt.
KEPT_DETAILS: tuple[str, ...] = ("employment_code", "dental_benefit_code", "rpp_number")
#: Bases (``PayRunLine.bases`` keys) → the earnings box they feed.
EARNINGS_BOXES: dict[str, str] = {"insurable": "24", "pensionable": "26", "qpip_insurable": "56"}


@dataclass
class T4Draft:
    """The boxes of one worker in one province of employment before they are written."""

    worker: Any
    province: str
    raw: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))
    bases: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))
    employer: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))
    caps: dict[str, Decimal] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    sources: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pay_dates: list[dt.date] = field(default_factory=list)
    lines_without_bases: int = 0

    @property
    def holder_key(self) -> str:
        return f"worker:{self.worker.pk}"

    @property
    def quebec(self) -> bool:
        return self.province == QUEBEC

    def earnings_box(self, box: str) -> Decimal | None:
        """Box 24 / 26 / 56: the bases total capped at the edition maximum (None: not reported)."""
        key = {v: k for k, v in EARNINGS_BOXES.items()}[box]
        if box == "24" and self.details.get("exempt_ei"):
            return None
        if box == "26" and self.details.get("exempt_cpp_qpp"):
            return None
        if box == "56" and (not self.quebec or self.details.get("exempt_ppip")):
            return None
        total = self.bases.get(key, ZERO)
        cap = self.caps.get(box)
        return min(total, cap) if cap is not None else total

    @property
    def boxes(self) -> dict[str, Decimal]:
        values = dict(self.raw)
        for box in EARNINGS_BOXES.values():
            amount = self.earnings_box(box)
            if amount is not None:
                values[box] = amount
        rounded = {code: box_catalogue.money(v) for code, v in values.items()}
        kept = {code: v for code, v in rounded.items() if v > 0}
        return dict(
            sorted(kept.items(), key=lambda kv: box_catalogue.box_sort_key(SlipType.T4, kv[0]))
        )

    @property
    def negative_boxes(self) -> list[str]:
        return [code for code, v in self.raw.items() if box_catalogue.money(v) < 0]


@dataclass(frozen=True)
class BuildResult:
    created: int
    updated: int
    removed: int
    slips: list[Slip]


def _types_by_code(organisation: Any) -> dict[str, Any]:
    from numo9.payroll.models import PayItemType

    return {
        t.code: t
        for t in PayItemType.objects.filter(organisation=organisation, deleted_at__isnull=True)
    }


def item_boxes(item: Any, by_code: dict[str, Any]) -> list[str]:
    """The T4 boxes and codes an item's amount adds to (module docstring)."""
    from numo9.payroll.box_codes import reporting_of
    from numo9.payroll.models import PayItemKind

    if item.kind == PayItemKind.STATUTORY:
        box = STATUTORY_BOXES.get(item.code)
        return [box] if box else []
    item_type = item.item_type or by_code.get(item.code)
    if item_type is not None:
        if item_type.not_reported:
            return []
        return [
            code
            for slip, code in reporting_of(item_type)
            if slip == "T4" and code not in NON_AMOUNT_BOXES
        ]
    if item.kind == PayItemKind.EARNING:
        return ["14"]
    if item.kind == PayItemKind.BENEFIT:
        return ["14", "40"]
    return []


def year_constants(tax_year: int, province: str) -> Any:
    """The edition in force on 31 December of the tax year for the province (None: none)."""
    from numo9.payroll.constants import constants_for
    from numo9.payroll.models import PayrollError

    try:
        return constants_for(dt.date(tax_year, 12, 31), province)
    except PayrollError:
        return None


def _caps(constants: Any, quebec: bool) -> dict[str, Decimal]:
    if constants is None:
        return {}
    caps = {"24": Decimal(constants.ei.mie), "26": Decimal(constants.pension.ympe)}
    if quebec and constants.qpip is not None:
        caps["56"] = Decimal(constants.qpip.max_insurable)
    return caps


def _exemptions(draft: T4Draft, constants: Any, tax_year: int) -> dict[str, bool]:
    from numo9.payroll.statutory.inputs import pension_status, record_for
    from numo9.people.classification import payroll_treatment

    last_day = max(draft.pay_dates) if draft.pay_dates else dt.date(tax_year, 12, 31)
    worker = draft.worker
    treatment = payroll_treatment(worker, last_day)
    record = record_for(worker, last_day)
    exempt_ei = bool(record.ei_exempt or not treatment.withhold_ei)
    exempt_pension = not treatment.withhold_cpp_qpp
    if constants is not None and not exempt_pension:
        _reason, months = pension_status(
            getattr(worker, "date_of_birth", None),
            record,
            constants,
            dt.date(tax_year, 12, 31),
        )
        exempt_pension = months == 0
    exempt_ppip = draft.quebec and exempt_ei and draft.raw.get("55", ZERO) == 0
    return {"exempt_cpp_qpp": exempt_pension, "exempt_ei": exempt_ei, "exempt_ppip": exempt_ppip}


def posted_lines(organisation: Any, tax_year: int) -> Any:
    """The pay-run lines the T4 reads (module docstring), oldest pay first."""
    from numo9.payroll.models import POSTED_STATUSES, PayRunLine, PayRunType

    return (
        PayRunLine.objects.filter(
            organisation=organisation,
            run__deleted_at__isnull=True,
            run__journal__isnull=False,
            run__status__in=sorted(POSTED_STATUSES),
            run__pay_date__gte=dt.date(tax_year, 1, 1),
            run__pay_date__lte=dt.date(tax_year, 12, 31),
        )
        .exclude(run__run_type=PayRunType.REVERSAL)
        .select_related("worker", "run")
        .order_by("run__pay_date", "run_id", "pk")
    )


def collect(organisation: Any, tax_year: int) -> list[T4Draft]:
    """The T4 drafts of the tax year — one per worker and province — with their unrounded
    boxes, uncapped bases, employer contributions and sources (module docstring)."""
    from numo9.payroll.models import PayItemKind, PayRunItem
    from numo9.payroll.statutory.inputs import province_of
    from numo9.people.classification import payroll_treatment

    with org_context(organisation):
        by_code = _types_by_code(organisation)
        lines = list(posted_lines(organisation, tax_year))
        items: dict[int, list[Any]] = defaultdict(list)
        for item in (
            PayRunItem.objects.filter(line__in=lines)
            .select_related("item_type")
            .order_by("line_id", "sort", "pk")
        ):
            items[item.line_id].append(item)
        drafts: dict[tuple[int, str], T4Draft] = {}
        for line in lines:
            run = line.run
            if payroll_treatment(line.worker, run.pay_date).slip != "T4":
                continue
            province = str(line.province or province_of(run, line))
            draft = drafts.setdefault(
                (line.worker_id, province), T4Draft(worker=line.worker, province=province)
            )
            draft.pay_dates.append(run.pay_date)
            line_boxes: dict[str, Decimal] = defaultdict(lambda: ZERO)
            for item in items[line.pk]:
                amount = Decimal(item.amount)
                if item.kind == PayItemKind.EMPLOYER and item.code in EMPLOYER_KEYS:
                    draft.employer[EMPLOYER_KEYS[item.code]] += amount
                    continue
                for box in item_boxes(item, by_code):
                    line_boxes[box] += amount
            bases = line.bases or {}
            if not bases:
                draft.lines_without_bases += 1
            for key in EARNINGS_BOXES:
                value = Decimal(str(bases.get(key) or "0"))
                if key == "qpip_insurable" and province != QUEBEC:
                    continue
                draft.bases[key] += value
            for box, amount in line_boxes.items():
                draft.raw[box] += amount
            draft.sources.append(
                {
                    "type": "pay_run",
                    "id": str(run.public_id),
                    "run": run.number,
                    "pay_date": run.pay_date.isoformat(),
                    "boxes": {
                        box: box_catalogue.as_text(v)
                        for box, v in sorted(line_boxes.items())
                        if v != 0
                    },
                }
            )
        found: list[T4Draft] = []
        for draft in drafts.values():
            constants = year_constants(tax_year, draft.province)
            draft.caps = _caps(constants, draft.quebec)
            draft.details = _exemptions(draft, constants, tax_year)
            if constants is None:
                draft.warnings.append(
                    _(
                        "No payroll tables of %(year)s for %(province)s: boxes 24, 26 and 56 are "
                        "not capped."
                    )
                    % {"year": tax_year, "province": draft.province}
                )
            if draft.lines_without_bases:
                draft.warnings.append(
                    _(
                        "%(count)s pays have no calculated bases: boxes 24, 26 and 56 leave them "
                        "out."
                    )
                    % {"count": draft.lines_without_bases}
                )
            for box in draft.negative_boxes:
                draft.warnings.append(
                    _("Box %(box)s adds up to less than zero: it is left off the slip.")
                    % {"box": box}
                )
            if draft.boxes:
                found.append(draft)
        found.sort(
            key=lambda d: (
                d.worker.legal_last_name.lower(),
                d.worker.legal_first_name.lower(),
                d.worker.pk,
                d.province,
            )
        )
        return found


def employer_contributions(organisation: Any, tax_year: int) -> dict[str, Decimal]:
    """The employer's CPP / CPP2 / EI of the year's T4 pay (T4 Summary, N-08-T08), to the cent."""
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for draft in collect(organisation, tax_year):
        for key, value in draft.employer.items():
            totals[key] += value
    return {
        key: box_catalogue.money(totals[key])
        for key in ("employer_cpp", "employer_cpp2", "employer_ei")
    }


@transaction.atomic
def build_t4_slips(slip_year: SlipYear, user: Any = None) -> BuildResult:
    """Write the T4 slips of an open slip year from ``collect`` (module docstring)."""
    if slip_year.status != SlipYearStatus.OPEN:
        raise YearendError.on(
            "status",
            gettext_lazy(
                "Slips can be rebuilt only while the year is open. Use an amendment instead."
            ),
            "yearend.slip_year.locked",
        )
    organisation = slip_year.organisation
    drafts = collect(organisation, slip_year.tax_year)
    created = updated = removed = 0
    slips: list[Slip] = []
    with org_context(organisation):
        current = {
            (slip.holder_key, slip.province): slip
            for slip in Slip.objects.select_for_update().filter(
                slip_year=slip_year,
                slip_type=SlipType.T4,
                is_current=True,
                deleted_at__isnull=True,
            )
        }
        for draft in drafts:
            slip = current.pop((draft.holder_key, draft.province), None)
            kept = {
                k: v for k, v in ((slip.details or {}) if slip else {}).items() if k in KEPT_DETAILS
            }
            values = {
                "boxes": {code: box_catalogue.as_text(v) for code, v in draft.boxes.items()},
                "details": {**draft.details, **kept},
                "sources": draft.sources,
            }
            if slip is not None and slip.report_type == ReportType.ORIGINAL:
                if any(getattr(slip, name) != value for name, value in values.items()):
                    for name, value in values.items():
                        setattr(slip, name, value)
                    slip.save()
                    updated += 1
            else:
                slip = Slip(
                    organisation=organisation,
                    slip_year=slip_year,
                    slip_type=SlipType.T4,
                    worker=draft.worker,
                    province=draft.province,
                    created_by=user if getattr(user, "is_authenticated", False) else None,
                    **values,
                )
                slip.save()
                created += 1
            slips.append(slip)
        for stale in current.values():
            stale.is_current = False
            stale.save(update_fields=["is_current", "updated_at"])
            stale.soft_delete()
            removed += 1
    return BuildResult(created, updated, removed, slips)

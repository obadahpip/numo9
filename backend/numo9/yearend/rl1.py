"""RL-1 data export (N-08-T16): the Québec RL-1 boxes of every employee employed in Québec, from
the posted payroll of the tax year, in the Revenu Québec layout kept as **data**
(``data/rl1_layout.json``: identification columns, the boxes in slip order with their RQ field
names, the statutory codes and bases that feed boxes — status "to confirm" against the RQ
specification of the year).

**Which pay** — every pay-run line with ``province = "QC"`` (the province of employment snapshot of
the line, N-02) of a run that has its payroll journal and a pay date in the tax year. A reversal
(N-02-T11) negates its run fully, so a voided run and its reversal run are both left out — the
reversal's copied lines carry neither the item types nor the bases, so adding them would misplace
the amounts. Amounts are signed (correction runs) and summed per employee, then rounded half-up
to the cent; an employee whose boxes are all zero is left out (no RL-1 is issued).

**Which box** — per pay-run item:

- an item of an N-03 pay item type goes where the type's ``rl1_box`` says, and also to the box
  that box is included in (``T4BoxCode.included_in``: L, M, J, K, S, T, V, W → A) —
  ``numo9.payroll.box_codes.reporting_of``; a type without an RL-1 box (or ``not_reported``) adds
  nothing;
- the generated earnings of N-02 (salary, hourly, overtime — no item type) go to box A;
- the statutory deductions of N-04 by code (``statutory_codes``): QPP → B, second QPP → B-1, EI →
  C, QPIP → H, Québec income tax → E (seam: the N-04 engine writes those codes; tested with
  fixture runs holding them);
- box G (QPP pensionable salary) and box I (QPIP insurable salary) = Σ the lines' bases
  (``PayRunLine.bases``: pensionable / qpip_insurable, N-03-T08) — maximums are the engine's (the
  bases it records); a line without bases is named in ``warnings``.

``rl1_export(organisation, tax_year)`` → ``RL1Export`` (rows with the full SIN — the export is
for filing, the API asks ``payroll.sin.view`` — and the boxes; ``csv()`` with the RQ field names
as headers, ``as_json()``).
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue

LAYOUT_FILE = Path(__file__).resolve().parent / "data" / "rl1_layout.json"
QUEBEC = "QC"
ZERO = Decimal("0")


@cache
def layout() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(LAYOUT_FILE.read_text(encoding="utf-8"))
    return data


def box_order() -> list[str]:
    return [str(b["box"]) for b in layout()["boxes"]]


def box_title(box: str, language: str = "en") -> str:
    """The box title in English or French (N-03 reference table, then the layout's own)."""
    from numo9.payroll.box_codes import find

    row = find("RL1", box)
    if row is not None:
        return str(row.title_in(language))
    titles = layout().get("box_titles", {}).get(box)
    if titles:
        return str(titles[1] if language.lower().startswith("fr") else titles[0])
    return box


@dataclass
class RL1Row:
    worker: Any
    boxes: dict[str, Decimal]
    sources: list[str] = field(default_factory=list)

    def identification(self) -> dict[str, str]:
        w = self.worker
        return {
            "employee_number": w.employee_number,
            "sin": w.sin or "",
            "last_name": w.legal_last_name,
            "first_name": w.legal_first_name,
            "address_line1": w.address_line1,
            "address_line2": w.address_line2,
            "city": w.city,
            "province": w.province or "",
            "postal_code": w.postal_code,
        }


@dataclass
class RL1Export:
    tax_year: int
    rows: list[RL1Row]
    warnings: list[str] = field(default_factory=list)

    def totals(self) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for row in self.rows:
            box_catalogue.add_boxes(totals, row.boxes)
        return {box: totals[box] for box in box_order() if box in totals}

    def csv(self) -> str:
        spec = layout()
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\r\n")
        boxes = box_order()
        writer.writerow([c["rq"] for c in spec["columns"]] + [b["rq"] for b in spec["boxes"]])
        for row in self.rows:
            ident = row.identification()
            writer.writerow(
                [ident[c["field"]] for c in spec["columns"]]
                + [f"{row.boxes[b]:.2f}" if b in row.boxes else "" for b in boxes]
            )
        return out.getvalue()

    def as_json(self) -> dict[str, Any]:
        return {
            "tax_year": self.tax_year,
            "layout_version": layout()["version"],
            "rows": [
                {
                    **row.identification(),
                    "boxes": {box: f"{amount:.2f}" for box, amount in row.boxes.items()},
                }
                for row in self.rows
            ],
            "totals": {box: f"{amount:.2f}" for box, amount in self.totals().items()},
            "warnings": list(self.warnings),
        }


def _item_boxes(item: Any, statutory: dict[str, str]) -> list[str]:
    from numo9.payroll.box_codes import reporting_of
    from numo9.payroll.models import PayItemKind

    item_type = item.item_type
    if item_type is not None:
        if item_type.not_reported:
            return []
        return [code for slip, code in reporting_of(item_type) if slip == "RL1"]
    if item.kind == PayItemKind.EARNING:
        return [str(layout()["earning_box"])]
    if item.kind == PayItemKind.STATUTORY and item.code in statutory:
        return [statutory[item.code]]
    return []


def rl1_export(organisation: Any, tax_year: int) -> RL1Export:
    """The RL-1 rows of the tax year (module docstring)."""
    from numo9.payroll.models import POSTED_STATUSES, PayRunItem, PayRunLine, PayRunType

    spec = layout()
    statutory: dict[str, str] = spec["statutory_codes"]
    raw: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    workers: dict[int, Any] = {}
    warnings: list[str] = []
    with org_context(organisation):
        lines = (
            PayRunLine.objects.filter(
                province=QUEBEC,
                run__deleted_at__isnull=True,
                run__journal__isnull=False,
                run__status__in=sorted(POSTED_STATUSES),
                run__pay_date__gte=dt.date(tax_year, 1, 1),
                run__pay_date__lte=dt.date(tax_year, 12, 31),
            )
            .exclude(run__run_type=PayRunType.REVERSAL)
            .select_related("worker", "run")
            .order_by("run__pay_date", "pk")
        )
        line_list = list(lines)
        items = (
            PayRunItem.objects.filter(line__in=line_list)
            .select_related("item_type")
            .order_by("line_id", "sort", "pk")
        )
        for item in items:
            for box in _item_boxes(item, statutory):
                raw[item.line.worker_id][box] += Decimal(item.amount)
        for line in line_list:
            workers[line.worker_id] = line.worker
            bases = line.bases or {}
            if not bases:
                warnings.append(
                    _(
                        "%(name)s — pay run %(run)s: no calculated bases (boxes G and I left out "
                        "for this pay)."
                    )
                    % {"name": line.worker.legal_name, "run": line.run.number}
                )
                continue
            for box, key in spec["bases"].items():
                raw[line.worker_id][box] += Decimal(str(bases.get(key) or "0"))
        order = box_order()
        rows: list[RL1Row] = []
        for worker_id, worker in workers.items():
            boxes = {
                box: box_catalogue.money(raw[worker_id][box])
                for box in order
                if box in raw[worker_id] and box_catalogue.money(raw[worker_id][box]) != 0
            }
            if boxes:
                rows.append(RL1Row(worker=worker, boxes=boxes))
        rows.sort(key=lambda r: (r.worker.legal_last_name, r.worker.legal_first_name, r.worker.pk))
    return RL1Export(tax_year=tax_year, rows=rows, warnings=warnings)

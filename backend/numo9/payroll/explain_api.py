"""Explain this deduction (N-04-T24):
``GET /api/v1/o/<org>/payroll/runs/<run>/lines/<line>/explain``.

Returns the statutory calculation of one pay-run line as stored at its last calculation
(``PayRunLine.trace`` — ``CalcResult.as_dict()``, ADR-0016), never recomputed, so a posted run
explains the figures it was paid with:

- ``status`` — ``calculated``, ``not_calculated`` (``reason``: ``payroll.calc.no_edition`` — no
  tables in force for the pay date) or ``never_calculated`` (the run hasn't been calculated);
  ``stale`` — the run changed after the calculation (the explanation may be outdated);
- ``edition`` — the edition the line used (public id and name);
- ``items`` — the rows the engine wrote (``kind``, ``code``, ``amount``); ``maxima_reached``;
  ``maxima`` — each maximum reached with its amount and year (``review.maxima``, N-04-T25);
  ``warnings`` (codes, e.g. ``people.td1.missing``);
- ``results`` — the contributions, the federal tax (*A*, *K1* … *T1*, per pay) and the provincial
  tax (*T2* and the province's details);
- ``steps`` — the formula trace grouped by step in calculation order (``inputs``, ``cpp`` /
  ``qpp``, ``cpp2`` / ``qpp2``, ``ei``, ``qpip``, ``federal``, ``provincial``, ``bonus``): each
  entry the T4127 variable, its value (text), type, formula reference, edition, working and note;
- ``inputs`` — the assembled ``CalcInput`` (bases, *P*, TD1 claims, exemptions, YTD).

Permission ``payroll.runs.view`` (the card's ``payroll.run.view``), feature ``payroll.core.read``
(402 without Payroll). Another organisation's run, or a line of another run, is a 404.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission

from .models import PayrollEdition, PayRunLine
from .permissions import RUNS_VIEW
from .review import maxima
from .runs_api import READ, _run
from .statutory.trace import STEPS


def _edition(trace: dict[str, Any]) -> dict[str, Any] | None:
    stored = trace.get("edition") or {}
    if not stored.get("id"):
        return None
    found = PayrollEdition._base_manager.filter(pk=stored["id"]).first()
    return {
        "id": str(found.public_id) if found is not None else None,
        "name": stored.get("name") or (found.name if found is not None else ""),
    }


def _steps(trace: dict[str, Any]) -> list[dict[str, Any]]:
    entries = ((trace.get("trace") or {}).get("entries")) or []
    order = {step: index for index, step in enumerate(STEPS)}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        grouped.setdefault(str(entry.get("step", "")), []).append(entry)
    return [
        {"step": step, "entries": rows}
        for step, rows in sorted(grouped.items(), key=lambda kv: order.get(kv[0], len(order)))
    ]


def explanation(line: PayRunLine) -> dict[str, Any]:
    """The explanation of one line (module docstring)."""
    run = line.run
    trace: dict[str, Any] = dict(line.trace or {})
    status = str(trace.get("status") or "never_calculated")
    contributions = trace.get("contributions") or {}
    return {
        "line": str(line.public_id),
        "run": {
            "id": str(run.public_id),
            "number": run.number,
            "status": run.status,
            "pay_date": run.pay_date.isoformat(),
            "stale": run.stale,
        },
        "worker": {
            "id": str(line.worker.public_id),
            "name": line.worker.display_name,
            "employee_number": line.worker.employee_number,
        },
        "province": line.province,
        "status": status,
        "reason": trace.get("reason"),
        "message": trace.get("message"),
        "edition": _edition(trace),
        "items": [
            {"kind": kind, "code": code, "amount": amount}
            for kind, code, amount in trace.get("items") or []
        ],
        "maxima_reached": list(contributions.get("maxima_reached") or []),
        "maxima": maxima(trace),
        "warnings": list(trace.get("warnings") or []),
        "results": {
            "contributions": contributions or None,
            "federal": trace.get("federal"),
            "provincial": trace.get("provincial"),
        },
        "steps": _steps(trace),
        "inputs": trace.get("inputs"),
    }


class PayRunLineExplainView(APIView):
    queryset = PayRunLine._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_line_explain",
        summary="Explain a line's statutory deductions: every formula variable, value and edition",
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, run_public_id: Any, public_id: Any) -> Response:
        run = _run(run_public_id)
        line = (
            PayRunLine.objects.filter(run=run, public_id=public_id)
            .select_related("worker", "run")
            .first()
        )
        if line is None:
            raise NotFound(_("There's no line with this id in this pay run."))
        return Response(explanation(line))

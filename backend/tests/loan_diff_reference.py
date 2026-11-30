"""FN-02-T12 — reference version diffs, worked out from the **reference calculator A** schedules of
a fixture loan without and with its event (never by the engine's diff service). Written to
``tests/fixtures/finance/schedule_diffs.yaml``; regenerate from backend/ with::

    python -m tests.loan_diff_reference --write

A payment is *changed* when its date, opening, payment, interest, principal or closing differs,
*removed* when only the schedule without the event has it, *added* when only the new one has it."""

from __future__ import annotations

import argparse
import dataclasses
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import yaml

from tests import loan_reference_calculators as ref

OUT = ref.FIXTURES.parent / "schedule_diffs.yaml"
HEADER = (
    "# FN-02-T12 — version diff reference values. Written by tests/loan_diff_reference.py from\n"
    "# reference calculator A (never by the engine); regenerate from backend/ with\n"
    "#   python -m tests.loan_diff_reference --write\n"
)
FIELDS = ("date", "opening", "payment", "interest", "principal", "closing")


CENT = Decimal("0.01")


def _totals(lines: list[ref.Line]) -> dict[str, Any]:
    return {
        "count": len(lines),
        "total_interest": str(sum((ln.interest for ln in lines), Decimal("0.00")).quantize(CENT)),
        "total_paid": str(sum((ln.payment for ln in lines), Decimal("0.00")).quantize(CENT)),
        "final_payment": str(lines[-1].payment.quantize(CENT)),
        "payoff_date": lines[-1].date.isoformat(),
    }


def case(loan: str) -> dict[str, Any]:
    spec = next(s for s in ref.SPECS if s.id == loan)
    plain = dataclasses.replace(spec, rate_changes=(), extras=())
    old = {ln.n: ln for ln in ref.calculate_a(plain).lines}
    new = {ln.n: ln for ln in ref.calculate_a(spec).lines}
    changed: list[dict[str, Any]] = []
    for n in sorted(set(old) | set(new)):
        if n in old and n in new:
            fields = [f for f in FIELDS if getattr(old[n], f) != getattr(new[n], f)]
            if fields:
                changed.append({"n": n, "kind": "changed", "fields": fields})
        else:
            changed.append({"n": n, "kind": "removed" if n in old else "added", "fields": []})
    before, after = _totals(list(old.values())), _totals(list(new.values()))
    days = (
        ref._d(after["payoff_date"]) - ref._d(before["payoff_date"])  # noqa: SLF001
    ).days
    return {
        "loan": loan,
        "changes": changed,
        "before": before,
        "after": after,
        "delta": {
            "count": after["count"] - before["count"],
            "total_interest": str(
                Decimal(after["total_interest"]) - Decimal(before["total_interest"])
            ),
            "total_paid": str(Decimal(after["total_paid"]) - Decimal(before["total_paid"])),
            "payoff_days": days,
        },
    }


def diffs() -> dict[str, Any]:
    return {"cases": [case("early_repayment"), case("rate_change")]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    text = yaml.safe_dump(diffs(), sort_keys=False, allow_unicode=True, width=100)
    if args.write:
        OUT.write_text(HEADER + text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

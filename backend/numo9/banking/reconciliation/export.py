"""Reconciliation report export (F-05-T14): PDF, XLSX and CSV of the report the screen shows.

``report_body(report_dict, organisation, today=, language=)`` turns the report
(``report.ReconciliationReport.as_dict()``, what ``GET reconcile/report`` answers and the screen
renders) into a **report body** of the K-01 export infrastructure (``numo9.reports.exports``:
``header``, ``columns``, ``rows``, ``notes``), so the files are rendered by the same renderers as
every other report — Letter PDF on the document baseline, XLSX with totals as ``=SUM`` formulas,
CSV with a BOM. The rows are the screen's, in its order, with its labels and amounts:

1. *Summary* — Statement balance, Reconciled ledger balance, **Difference**;
2. *Explained by* — Unreconciled statement lines (n), Unpresented ledger items (n), Ledger balance;
3. *Unreconciled statement lines* — one row per line (date · description), then their total;
4. *Unpresented ledger items* — one row per journal line (date · journal · contact ·
   description), then their total;

and the footnote: progress, the opening reconciled balance it started from, and that
unreconciling asks for a reason and is audited. Nothing is recomputed: every amount is a value of
the report dict.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date, format_money
from numo9.reports.exports import export_report
from numo9.reports.header import report_header


def _day(value: str, locale: str) -> str:
    return format_date(dt.date.fromisoformat(value), locale)


def _row(key: str, label: str, amount: str, *, level: int = 0) -> dict[str, Any]:
    return {"key": key, "kind": "row", "label": label, "values": [amount], "level": level}


def _section(key: str, label: str) -> dict[str, Any]:
    return {"key": key, "kind": "section", "label": label, "values": [None], "level": 0}


def _total(key: str, label: str, amount: str) -> dict[str, Any]:
    return {"key": key, "kind": "total", "label": label, "values": [amount], "level": 0}


def _join(*parts: Any) -> str:
    return " · ".join(str(part) for part in parts if part not in (None, ""))


def report_rows(report: dict[str, Any], locale: str) -> list[dict[str, Any]]:
    """The screen's rows (module docstring), labels in ``locale``."""
    unreconciled = report["unreconciled_lines"]
    unpresented = report["unpresented"]
    with translation.override(locale):
        rows = [
            _section("summary", _("Summary")),
            _row("statement_balance", _("Statement balance"), report["statement_balance"]),
            _row(
                "reconciled_balance", _("Reconciled ledger balance"), report["reconciled_balance"]
            ),
            _total("difference", _("Difference"), report["difference"]),
            _section("explained", _("Explained by")),
            _row(
                "unreconciled_total",
                _("Unreconciled statement lines (%(count)s)") % {"count": unreconciled["count"]},
                unreconciled["total"],
            ),
            _row(
                "unpresented_total",
                _("Unpresented ledger items (%(count)s)") % {"count": unpresented["count"]},
                unpresented["total"],
            ),
            _row("ledger_balance", _("Ledger balance"), report["ledger_balance"]),
            _section("unreconciled", _("Unreconciled statement lines")),
        ]
        for line in unreconciled["results"]:
            rows.append(
                _row(
                    f"line:{line['id']}",
                    _join(_day(line["date"], locale), line["description"] or line["payee"]),
                    line["amount"],
                    level=1,
                )
            )
        rows.append(
            _total("unreconciled", _("Total unreconciled statement lines"), unreconciled["total"])
        )
        rows.append(_section("unpresented", _("Unpresented ledger items")))
        for item in unpresented["results"]:
            rows.append(
                _row(
                    f"ledger:{item['ref']}",
                    _join(
                        _day(item["date"], locale),
                        item["journal"]["number"],
                        item["contact"],
                        item["description"],
                    ),
                    item["amount"],
                    level=1,
                )
            )
        rows.append(
            _total("unpresented", _("Total unpresented ledger items"), unpresented["total"])
        )
    return rows


def report_notes(report: dict[str, Any], locale: str) -> str:
    progress = report["progress"]
    with translation.override(locale):
        lines = [
            _("%(done)s of %(total)s lines reconciled.")
            % {"done": progress["reconciled"], "total": progress["total"]}
        ]
        if report["opening_date"]:
            lines.append(
                _("Reconciled since the opening reconciled balance (%(amount)s on %(date)s).")
                % {
                    "amount": format_money(report["opening_balance"], locale),
                    "date": _day(report["opening_date"], locale),
                }
            )
        lines.append(
            _(
                "Reconciliation is optional. Unreconciling asks for a reason and is audited; "
                "reconciled lines in a locked bank period need the unlock permission."
            )
        )
    return "\n".join(lines)


def report_body(
    report: dict[str, Any], organisation: Any, *, today: dt.date, language: str | None = None
) -> dict[str, Any]:
    """The K-01 report body of the reconciliation report (module docstring)."""
    locale = (language or translation.get_language() or "en-ca").lower()
    as_of = dt.date.fromisoformat(report["as_of"])
    with translation.override(locale):
        title = _("Bank reconciliation — %(account)s") % {"account": report["bank_account"]["name"]}
        amount = _("Amount")
    header = report_header(
        organisation, title=title, today=today, as_of=as_of, language=locale
    ).as_dict()
    header["basis_label"] = ""  # cash/accrual basis and book don't apply to a bank statement
    header["book_label"] = ""
    return {
        "report": "bank_reconciliation",
        "header": header,
        "params": {"as_of": report["as_of"]},
        "columns": [{"key": "amount", "label": amount}],
        "rows": report_rows(report, locale),
        "totals": [],
        "notes": report_notes(report, locale),
    }


def export_reconciliation(
    report: dict[str, Any],
    organisation: Any,
    fmt: str,
    *,
    today: dt.date,
    language: str | None = None,
) -> tuple[str, str, bytes]:
    """``(filename, content_type, bytes)`` of the report as ``fmt`` (pdf, xlsx or csv)."""
    locale = (language or translation.get_language() or "en-ca").lower()
    body = report_body(report, organisation, today=today, language=locale)
    return export_report(body, fmt, locale)

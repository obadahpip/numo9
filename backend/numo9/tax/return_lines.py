"""GST/HST return lines (G-03-T03, T04): the GST34 lines 101–115 of a filing period, from the
posted tax lines (G-05-T02) dated in the period on the organisation's basis (G-06; cash basis:
G-05-T03). The mapping is ``docs/specs/gst-hst-return-line-mapping.md``.

``regular_lines(period, entries=…)`` → ``{line: Decimal}``:

- **101** — the net amount of sales lines whose tax code is taxable or zero-rated (each line
  once, whatever its components; exempt and out-of-scope supplies have no GST/HST tax line);
- **103** — the GST + HST of sales lines (credit notes and reversals negative);
- **104 / 107** — the late adjustments carried into the period (G-03-T08; a late adjustment
  is left out of the filed period it is dated in, amendments included) plus the amounts
  entered on the return (``entries``: ``104``, ``107``, ``110``, ``111``, ``113B``);
- **105** = 103 + 104 — equals the tax summary's GST/HST collected for the period (G-05);
- **106** — the claimable (recoverable) GST + HST of purchase lines;
- **108** = 106 + 107; **109** = 105 − 108; **112** = 110 + 111; **113A** = 109 − 112;
  **113C** = 113A + 113B; **114** = −113C when negative, else 0; **115** = 113C when positive.

``QST`` and ``PST`` never feed the GST34. ``as_text(lines)`` → the stored form (``"130.00"``).

**Line calculators (G-04-T03)** — one set for every return, parameterised by the tax the
registration files (``RETURN_KINDS``: an RT registration reads GST + HST, a QST registration
QST): ``supplies`` (101), ``collected`` (103 / 203), ``recoverable`` (106 ITCs / 206 ITRs — the
claimable share after the partial-recovery rules of G-01-T05, stored on each tax line),
``adjustments_added`` / ``adjustments_deducted`` (104 / 107, 204 / 207: the late adjustments
carried into the period). ``CALCULATORS`` names them as the return forms' ``source`` refer to
them (``qst.collected``…, G-04-T01), and ``form_lines(period, entries=…)`` fills an edition's
``amount`` lines from them (plus the amounts typed on ``accepts_entry`` lines), its ``entry``
lines from ``entries`` and its totals by their formulas: the FPZ-500 QST worksheet
(``qst_lines``). The GST34 keeps ``regular_lines`` (its totals are ``totals``; the stored
GST34 edition's formulas give the same figures, ``tests/test_tax_return_forms.py``).

On the QST worksheet line **101** is the supplies subject to QST: the net amount of sales lines
that carry QST (taxable codes) or whose code is zero-rated (zero-rated for both taxes); an
Ontario HST sale or an exempt one is not on it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .cash_basis import RecognisedLine, recognised_lines
from .tax_lines import KINDS

ZERO = Decimal("0.00")
LINES = (
    "101",
    "103",
    "104",
    "105",
    "106",
    "107",
    "108",
    "109",
    "110",
    "111",
    "112",
    "113A",
    "113B",
    "113C",
    "114",
    "115",
)
#: The lines entered on the return by hand (until G-09 brings instalments, Phase 4).
ENTRY_LINES = ("104", "107", "110", "111", "113B")
GST_KINDS = ("gst", "hst")
#: The tax a registration type's return reads (``tax_lines.KINDS`` key).
RETURN_KINDS = {"rt": "gst_hst", "qst": "qst"}
#: Where a late adjustment (stored as 104 / 107, G-03-T08) goes on each registration's return.
ADJUSTMENT_LINES = {"rt": {"104": "104", "107": "107"}, "qst": {"104": "204", "107": "207"}}


def _basis(period: Any) -> str:
    from .settings import report_basis

    return report_basis(period.organisation)[0]


def period_lines(
    period: Any, *, basis: str | None = None, kind: str | None = "gst_hst"
) -> list[RecognisedLine]:
    """The tax lines the period's return reads (GST/HST by default; ``kind=None``: every tax).
    The tax of a late adjustment dated in the period after it was filed is reported on the next
    open period's line 104 / 107 (204 / 207), never again here — not even on an amendment of
    this period (G-03-T14)."""
    from .models import LateAdjustment

    rows = recognised_lines(
        period.organisation,
        period.start,
        period.end,
        basis=basis or _basis(period),
        kind=kind,
    )
    carried = set(
        LateAdjustment.objects.filter(filed_period=period).values_list("journal_id", flat=True)
    )
    if not carried:
        return rows
    return [r for r in rows if r.line.entry_id not in carried]


def _taxable_codes(
    organisation: Any, codes: set[str], types: tuple[str, ...] | None = None
) -> set[str]:
    from .models import TaxCode, TaxCodeType

    return set(
        TaxCode.objects.filter(
            organisation=organisation,
            code__in=codes,
            type__in=types or (TaxCodeType.TAXABLE, TaxCodeType.ZERO_RATED),
        ).values_list("code", flat=True)
    )


def supply_rows(
    organisation: Any, lines: list[RecognisedLine], kind: str = "gst_hst"
) -> dict[tuple[int, int, int | None], RecognisedLine]:
    """The sales lines on line 101 of a ``kind`` return, once each (by journal line): those that
    carry ``kind``'s tax under a taxable code, or whose code is zero-rated."""
    from .models import TaxCodeType

    sales = [r for r in lines if r.side == "sales" and r.source == "document"]
    codes = {r.code for r in sales}
    taxable = _taxable_codes(organisation, codes, (TaxCodeType.TAXABLE,))
    zero = _taxable_codes(organisation, codes, (TaxCodeType.ZERO_RATED,))
    seen: dict[tuple[int, int, int | None], RecognisedLine] = {}
    for row in sales:
        if row.code in zero or (row.kind in KINDS[kind] and row.code in taxable):
            seen.setdefault((row.line.entry_id, row.line.line_no, row.line.reverses_id), row)
    return seen


def line_101(organisation: Any, lines: list[RecognisedLine], kind: str = "gst_hst") -> Decimal:
    return sum((r.basis for r in supply_rows(organisation, lines, kind).values()), ZERO)


def _d(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0")).quantize(Decimal("0.01"))
    except ArithmeticError:
        return ZERO


def totals(lines: dict[str, Decimal]) -> dict[str, Decimal]:
    """Lines 105 to 115 from 101, 103, 104, 106, 107, 110, 111 and 113B."""
    out = dict(lines)
    out["105"] = out["103"] + out["104"]
    out["108"] = out["106"] + out["107"]
    out["109"] = out["105"] - out["108"]
    out["112"] = out["110"] + out["111"]
    out["113A"] = out["109"] - out["112"]
    out["113C"] = out["113A"] + out["113B"]
    out["114"] = -out["113C"] if out["113C"] < 0 else ZERO
    out["115"] = out["113C"] if out["113C"] > 0 else ZERO
    return {line: out[line] for line in LINES}


# ---- line calculators (G-04-T03) ---------------------------------------------------------------


@dataclass
class ReturnBooks:
    """What a period's calculators read, fetched once: its tax lines (every tax: line 101 needs
    the zero-rated GST lines of a QST return) on the basis, and its late adjustments."""

    period: Any
    kind: str
    basis: str | None = None
    _lines: list[RecognisedLine] | None = field(default=None, repr=False)
    _adjustments: dict[str, str] | None = field(default=None, repr=False)

    @property
    def lines(self) -> list[RecognisedLine]:
        if self._lines is None:
            self._lines = period_lines(self.period, basis=self.basis, kind=None)
        return self._lines

    def of_kind(self, side: str) -> list[RecognisedLine]:
        return [r for r in self.lines if r.side == side and r.kind in KINDS[self.kind]]

    @property
    def adjustments(self) -> dict[str, str]:
        if self._adjustments is None:
            from .returns import adjustment_lines

            self._adjustments = adjustment_lines(self.period)
        return self._adjustments


def supplies(books: ReturnBooks) -> Decimal:
    """Line 101: supplies (module docstring)."""
    return line_101(books.period.organisation, books.lines, books.kind)


def collected(books: ReturnBooks) -> Decimal:
    """Line 103 / 203: the tax on sales by tax point (credit notes and reversals negative)."""
    return sum((r.tax for r in books.of_kind("sales")), ZERO)


def recoverable(books: ReturnBooks) -> Decimal:
    """Line 106 / 206: the claimable ITCs / ITRs of purchases (partial % applied, G-01-T05)."""
    return sum((r.recoverable for r in books.of_kind("purchase")), ZERO)


def adjustments_added(books: ReturnBooks) -> Decimal:
    """Line 104 / 204: late adjustments carried in that increase net tax (G-03-T08)."""
    return _d(books.adjustments["104"])


def adjustments_deducted(books: ReturnBooks) -> Decimal:
    """Line 107 / 207: late adjustments carried in that decrease net tax."""
    return _d(books.adjustments["107"])


Calculator = Callable[[ReturnBooks], Decimal]
#: The calculators by the name a return form's ``amount`` line gives as its ``source``.
CALCULATORS: dict[str, tuple[str, Calculator]] = {
    f"{prefix}.{name}": (kind, function)
    for prefix, kind in (("gst_hst", "gst_hst"), ("qst", "qst"))
    for name, function in (
        ("supplies", supplies),
        ("collected", collected),
        ("adjustments_added", adjustments_added),
        ("adjustments_deducted", adjustments_deducted),
        ("itc" if prefix == "gst_hst" else "itr", recoverable),
    )
}


def regular_lines(
    period: Any, *, entries: dict[str, Any] | None = None, basis: str | None = None
) -> dict[str, Decimal]:
    """The regular method's lines (module docstring)."""
    entries = entries or {}
    books = ReturnBooks(period, "gst_hst", basis)
    values = {
        "101": supplies(books),
        "103": collected(books),
        "104": adjustments_added(books) + _d(entries.get("104")),
        "106": recoverable(books),
        "107": adjustments_deducted(books) + _d(entries.get("107")),
        "110": _d(entries.get("110")),
        "111": _d(entries.get("111")),
        "113B": _d(entries.get("113B")),
    }
    return totals(values)


def return_form(period: Any) -> Any:
    """The form edition of the period's return; refused when none is in force."""
    from django.utils.translation import gettext as _

    from .models import TaxError
    from .return_forms import form_for_period

    form = form_for_period(period)
    if form is None:
        raise TaxError(
            _("No return form is in force for %(period)s.") % {"period": str(period)},
            code="tax.return.no_form",
        )
    return form


def entry_lines(form: Any) -> tuple[str, ...]:
    """The lines of an edition a person types an amount on (``entry`` or ``accepts_entry``)."""
    return tuple(
        row.line
        for row in form.lines.order_by("position")
        if row.kind == "entry" or row.accepts_entry
    )


def form_lines(
    period: Any,
    *,
    entries: dict[str, Any] | None = None,
    basis: str | None = None,
    form: Any = None,
) -> dict[str, Decimal]:
    """Every line of the period's form edition from the books and ``entries`` (module
    docstring); a calculator the edition names that doesn't exist is refused."""
    from django.utils.translation import gettext as _

    from .models import TaxError

    form = form or return_form(period)
    entries = entries or {}
    books: dict[str, ReturnBooks] = {}
    values: dict[str, Decimal] = {}
    for row in form.lines.order_by("position"):
        if row.kind == "total":
            continue
        amount = ZERO
        if row.kind == "amount":
            found = CALCULATORS.get(row.source)
            if found is None:
                raise TaxError(
                    _("Line %(line)s names an unknown calculator %(source)s.")
                    % {"line": row.line, "source": row.source},
                    code="tax.return.calculator",
                )
            kind, calculator = found
            amount = calculator(books.setdefault(kind, ReturnBooks(period, kind, basis)))
        if row.kind == "entry" or row.accepts_entry:
            amount += _d(entries.get(row.line))
        values[row.line] = amount
    from .return_forms import evaluate

    return evaluate(form, values)


def qst_lines(
    period: Any, *, entries: dict[str, Any] | None = None, basis: str | None = None
) -> dict[str, Decimal]:
    """The FPZ-500 (QST part) lines of a QST filing period (G-04-T03)."""
    return form_lines(period, entries=entries, basis=basis)


def as_text(lines: dict[str, Decimal]) -> dict[str, str]:
    return {line: f"{value:.2f}" for line, value in lines.items()}


#: The lines whose figure is a sum of documents (G-03-T05); the others are sums of lines.
DRILL_LINES = ("101", "103", "104", "106", "107")
#: The GST34 lines shown as totals (bold, ruled above) on the worksheet and its exports.
TOTAL_LINES = frozenset({"105", "108", "109", "112", "113A", "113C"})


def layout(period: Any) -> list[dict[str, Any]]:
    """The worksheet's lines for a period's return, in form order, with their labels in the
    active language: ``{"line", "label", "drill", "entry", "total"}`` — one layout for the
    GST/HST and the QST return (G-04-T08). The QST lines come from the FPZ-500 edition in
    force (data); a ``total`` line shown bold is a sum (``max``/``min`` lines — refund,
    payment — are not)."""
    if period.registration.type == "qst":
        form = return_form(period)
        return [
            {
                "line": row.line,
                "label": row.label,
                "drill": row.drill,
                "entry": row.kind == "entry" or row.accepts_entry,
                "total": row.kind == "total" and not row.formula.startswith(("max(", "min(")),
            }
            for row in form.lines.order_by("position")
        ]
    labels = line_labels()
    return [
        {
            "line": line,
            "label": labels[line],
            "drill": line in DRILL_LINES,
            "entry": line in ENTRY_LINES,
            "total": line in TOTAL_LINES,
        }
        for line in LINES
    ]


def drill_source(period: Any, line: str) -> str | None:
    """The calculator behind a line that lists its documents (the form edition's ``drill``
    lines), None for a line that is a sum of lines or typed."""
    from .return_forms import form_for_period

    form = form_for_period(period)
    if form is None:
        return None
    row = form.lines.filter(line=line, drill=True, kind="amount").first()
    return row.source if row is not None else None


def drill_down(period: Any, line: str, *, basis: str | None = None) -> list[dict[str, Any]]:
    """The documents behind a line (G-03-T05; QST lines G-04-T08), each with its share of the
    line: their sum is the line's figure from the books (entries typed on the return aside).
    The adjustment lines (104 / 107, 204 / 207) list the late adjustments carried into the
    period. Which line lists what is the form edition's data (``drill`` and ``source``)."""
    from numo9.tax.reports import documents_of

    from .returns import late_adjustment_rows

    source = drill_source(period, line)
    if source is None or source not in CALCULATORS:
        return []
    kind, calculator = CALCULATORS[source]
    if calculator in (adjustments_added, adjustments_deducted):
        stored = "104" if calculator is adjustments_added else "107"
        return [
            {
                "entry": row["journal"],
                "number": str(row["journal_number"]),
                "date": row["document_date"],
                "amount": row["amount"],
                "detail": {"filed_period": row["filed_period"]},
            }
            for row in late_adjustment_rows(period)
            if row["line"] == stored
        ]
    books = ReturnBooks(period, kind, basis)
    shares: dict[int, Decimal] = {}
    entries: dict[int, Any] = {}
    if calculator is supplies:
        for row in supply_rows(period.organisation, books.lines, kind).values():
            shares[row.line.entry_id] = shares.get(row.line.entry_id, ZERO) + row.basis
            entries[row.line.entry_id] = row.line.entry
    else:
        side, amount = ("sales", "tax") if calculator is collected else ("purchase", "recoverable")
        for row in books.of_kind(side):
            value = getattr(row, amount)
            shares[row.line.entry_id] = shares.get(row.line.entry_id, ZERO) + value
            entries[row.line.entry_id] = row.line.entry
    documents = documents_of(period.organisation, list(entries.values()))
    out = []
    for entry_id, value in shares.items():
        entry = entries[entry_id]
        doc = documents[entry_id]
        out.append(
            {
                "entry": str(entry.public_id),
                "number": doc["number"],
                "journal": doc["journal"],
                "contact": doc["contact"],
                "date": entry.date.isoformat(),
                "type": doc["type"],
                "url": doc["url"],
                "amount": f"{value:.2f}",
            }
        )
    return sorted(out, key=lambda r: (r["date"], r["number"]))


def line_labels() -> dict[str, str]:
    """The GST34 line labels in the active language (CRA's English and French, G-03-T16)."""
    from django.utils.translation import gettext as _

    return {
        "101": _("Sales and other revenue"),
        "103": _("GST/HST collected or collectible"),
        "104": _("Adjustments to be added to the net tax"),
        "105": _("Total GST/HST and adjustments for period"),
        "106": _("Input tax credits (ITCs) for the current period"),
        "107": _("Adjustments to be deducted"),
        "108": _("Total ITCs and adjustments"),
        "109": _("Net tax"),
        "110": _("Instalments and other annual filer payments"),
        "111": _("Rebates"),
        "112": _("Total other credits"),
        "113A": _("Balance (line 109 minus line 112)"),
        "113B": _("Other debits"),
        "113C": _("Balance (line 113 A plus line 113 B)"),
        "114": _("Refund claimed"),
        "115": _("Payment enclosed"),
    }

"""Field parsers of receipts and bills (E-05-T06): pure functions over the printed lines.

Every parser answers ``Found`` values: the normalised value, the parser's **certainty** (0–1: how
sure the pattern is, before the source quality and the cross-checks of E-05-T07) and the line it
came from (for the region highlight).

- **Amounts** — ``$1,234.56``, ``1 234,56 $`` (fr-CA), ``1234.56``, ``(12.00)`` / ``-12.00``; OCR
  splits like ``435. 81`` or ``435, 81`` are joined. Space-grouped thousands (``1 028,23``) are read
  only after a label (``TOTAL 1 028,23 $``) — on an item line ``boite de 12 168,14`` is 168.14.
  Rates (``13 %``, ``9,975 %``) are never amounts.
- **Dates** — ISO ``2026-11-14``; ``Nov 14, 2026`` / ``14 Nov 2026`` / ``14 novembre 2026`` /
  ``le 14 nov. 2026``; numeric ``14/11/2026``: unambiguous when a part is above 12, otherwise
  day-first for French documents and month-first for English ones, with a low certainty. A date
  on a line labelled ``Date`` / ``Le`` / ``Invoice date`` / ``Date de facture`` wins; due dates
  (``Due``, ``Échéance``) are kept apart.
- **Totals** — ``Subtotal`` / ``Sous-total``; ``Total`` / ``Amount due`` / ``Montant dû`` /
  ``Total à payer`` (the last labelled total of the document).
- **Taxes** — ``GST`` / ``TPS``, ``HST`` / ``TVH``, ``QST`` / ``TVQ``, ``PST`` / ``RST`` / ``TVP``
  amounts (the amount after the label and its rate); a line that prints a registration number is
  not a tax amount.
- **Numbers** — Business Number from a GST/HST program account (``123456782 RT0001``, spaces and
  dashes allowed, CRA check digit verified) or a printed ``BN``; QST number ``1234567890 TQ 0001``.
- **Invoice number** — after ``Invoice #`` / ``Invoice No.`` / ``Receipt #`` / ``Facture no`` /
  ``No de facture`` / ``N° de facture`` / ``Facture``.
- **Supplier name** — the first line of the first page that reads like a name (not an address,
  number, date or label).
- **Currency** — USD / US$ / EUR when printed, else CAD.
- Signals: ``credit_note`` (credit note / note de crédit / negative total), ``several_invoices``
  (more than one invoice number or total block).
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .providers.base import Line

MONTHS: dict[str, int] = {}
for number, names in enumerate(
    (
        ("jan", "january", "janv", "janvier"),
        ("feb", "february", "fev", "fevr", "fevrier"),
        ("mar", "march", "mars"),
        ("apr", "april", "avr", "avril"),
        ("may", "mai"),
        ("jun", "june", "juin"),
        ("jul", "july", "juil", "juillet"),
        ("aug", "august", "aou", "aout"),
        ("sep", "sept", "september", "septembre"),
        ("oct", "october", "octobre"),
        ("nov", "november", "novembre"),
        ("dec", "december", "decembre"),
    ),
    1,
):
    for name in names:
        MONTHS[name] = number


@dataclass(frozen=True)
class Found:
    value: str
    certainty: float
    line: Line | None = None
    raw: str = ""


def fold(text: str) -> str:
    """Lower case without accents: ``Échéance`` → ``echeance``."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def clean(text: str) -> str:
    """OCR repairs: ``435. 81`` → ``435.81``, ``$ 12`` → ``$12``, non-breaking spaces."""
    text = text.replace(" ", " ").replace(" ", " ")
    text = re.sub(r"(\d)\s*([.,])\s+(\d{2})(?!\d)", r"\1\2\3", text)
    text = re.sub(r"\$\s+(\d)", r"$\1", text)
    return text


# ---- amounts -------------------------------------------------------------------------------

RATE = re.compile(r"\d{1,2}(?:[.,]\d{1,3})?\s*%")
_PLAIN = r"\d{1,3}(?:[,.]\d{3})+[.,]\d{2}|\d+[.,]\d{2}"
_SPACED = r"\d{1,3}(?: \d{3})+,\d{2}|\d{1,3}(?: \d{3})+\.\d{2}"
AMOUNT = re.compile(rf"(?<![\d.,])(?P<neg>[-(])?\s*\$?\s*(?P<num>{_PLAIN})(?![\d.,]*\d)")
AMOUNT_SPACED = re.compile(
    rf"(?<![\d.,])(?P<neg>[-(])?\s*\$?\s*(?P<num>{_SPACED}|{_PLAIN})(?![\d.,]*\d)"
)
DATE_LIKE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b")


def to_decimal(number: str) -> Decimal | None:
    """``1,234.56`` / ``1 234,56`` / ``1.234,56`` → Decimal: the last separator before two digits
    is the decimal point, the others group thousands."""
    digits = number.replace(" ", "")
    head, tail = digits[:-3], digits[-2:]
    head = head.replace(",", "").replace(".", "")
    try:
        return Decimal(f"{head}.{tail}")
    except InvalidOperation:
        return None


def amounts(text: str, *, spaced: bool = False) -> list[Decimal]:
    """Every amount printed in ``text`` (module docstring), left to right."""
    text = DATE_LIKE.sub(" ", RATE.sub(" ", clean(text)))
    pattern = AMOUNT_SPACED if spaced else AMOUNT
    out = []
    for match in pattern.finditer(text):
        value = to_decimal(match.group("num"))
        if value is None:
            continue
        if match.group("neg"):
            value = -value
        out.append(value)
    return out


def last_amount(text: str, *, spaced: bool = True) -> Decimal | None:
    found = amounts(text, spaced=spaced)
    return found[-1] if found else None


def money(value: Decimal) -> str:
    return f"{value:.2f}"


# ---- labelled lines ------------------------------------------------------------------------

SUBTOTAL = re.compile(r"\b(sub\s*-?\s*total|sous\s*-?\s*total|montant\s+avant\s+taxes)\b")
TOTAL = re.compile(
    r"\b(total|amount\s+due|balance\s+due|montant\s+du|total\s+a\s+payer|grand\s+total)\b"
)
NOT_TOTAL = re.compile(r"\b(sub|sous|total\s+(tax|taxes)|taxes?\s+total|items?)\b")
TAXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hst", re.compile(r"\b(hst|tvh)\b")),
    ("qst", re.compile(r"\b(qst|tvq)\b")),
    ("pst", re.compile(r"\b(pst|rst|tvp)\b")),
    ("gst", re.compile(r"\b(gst|tps)\b")),
)
REGISTRATION_LINE = re.compile(
    r"\d{9}\s*-?\s*rt|\d{10}\s*-?\s*tq|\b(no|reg|registration|#|n°)\b.*\d{6,}|\d{9,}"
)


def _after_label(text: str, label: re.Match[str]) -> str:
    return text[label.end() :]


def labelled_amount(line: Line, label: re.Pattern[str]) -> Decimal | None:
    folded = fold(clean(line.text))
    match = label.search(folded)
    if match is None:
        return None
    return last_amount(_after_label(folded, match), spaced=True)


def subtotal(lines: list[Line]) -> Found | None:
    for line in lines:
        value = labelled_amount(line, SUBTOTAL)
        if value is not None:
            return Found(money(value), 0.95, line, line.text)
    return None


def total(lines: list[Line]) -> Found | None:
    """The last labelled total (a receipt may print "Total" before tips or a balance due)."""
    best: Found | None = None
    for line in lines:
        folded = fold(clean(line.text))
        if NOT_TOTAL.search(folded) or SUBTOTAL.search(folded):
            continue
        value = labelled_amount(line, TOTAL)
        if value is not None:
            best = Found(money(value), 0.95, line, line.text)
    return best


def taxes(lines: list[Line]) -> dict[str, Found]:
    """Tax amounts by kind (gst, hst, qst, pst); a kind printed twice is summed."""
    out: dict[str, Found] = {}
    for line in lines:
        folded = fold(clean(line.text))
        if REGISTRATION_LINE.search(folded) or SUBTOTAL.search(folded):
            continue
        if TOTAL.search(folded) and not re.search(r"\b(gst|hst|tps|tvh|qst|tvq|pst|rst)\b", folded):
            continue
        for kind, label in TAXES:
            match = label.search(folded)
            if match is None:
                continue
            value = last_amount(_after_label(folded, match), spaced=True)
            if value is None:
                continue
            if kind in out:
                summed = Decimal(out[kind].value) + value
                out[kind] = Found(money(summed), out[kind].certainty * 0.9, line, line.text)
            else:
                out[kind] = Found(money(value), 0.9, line, line.text)
            break
    return out


# ---- dates ---------------------------------------------------------------------------------

ISO = re.compile(r"\b(20\d{2}|19\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b")
NUMERIC = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b")
WORDY_DMY = re.compile(r"\b(\d{1,2})(?:er)?\s+([a-z]{3,9})\.?,?\s+(\d{4})\b")
WORDY_MDY = re.compile(r"\b([a-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b")
DATE_LABEL = re.compile(r"\b(date|le|dated|invoice\s+date|date\s+de\s+facture|issued|emis)\b")
DUE_LABEL = re.compile(r"\b(due|echeance|payable\s+by|a\s+payer\s+avant)\b")


def _date(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def dates_in(text: str, language: str = "en") -> list[tuple[dt.date, float]]:
    """Dates printed in ``text`` with the pattern's certainty."""
    folded = fold(text)
    found: list[tuple[dt.date, float]] = []
    for match in ISO.finditer(folded):
        day = _date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if day:
            found.append((day, 0.97))
    for match in WORDY_DMY.finditer(folded):
        month = (
            MONTHS.get(match.group(2)[:9])
            or MONTHS.get(match.group(2)[:4])
            or MONTHS.get(match.group(2)[:3])
        )
        if month:
            day = _date(int(match.group(3)), month, int(match.group(1)))
            if day:
                found.append((day, 0.95))
    for match in WORDY_MDY.finditer(folded):
        month = MONTHS.get(match.group(1)) or MONTHS.get(match.group(1)[:3])
        if month:
            day = _date(int(match.group(3)), month, int(match.group(2)))
            if day:
                found.append((day, 0.95))
    if not found:
        for match in NUMERIC.finditer(folded):
            first, second, year_text = int(match.group(1)), int(match.group(2)), match.group(3)
            year = int(year_text) + (2000 if len(year_text) == 2 else 0)
            if first > 12 and second <= 12:
                day, certainty = _date(year, second, first), 0.9
            elif second > 12 and first <= 12:
                day, certainty = _date(year, first, second), 0.9
            elif language == "fr":
                day, certainty = _date(year, second, first), 0.6
            else:
                day, certainty = _date(year, first, second), 0.5
            if day:
                found.append((day, certainty * (0.9 if len(year_text) == 2 else 1.0)))
    return found


def document_date(lines: list[Line], language: str = "en") -> Found | None:
    """The document's date: on a date-labelled line first, else the first date that isn't due."""
    fallback: Found | None = None
    for line in lines:
        folded = fold(line.text)
        found = dates_in(line.text, language)
        if not found:
            continue
        day, certainty = found[0]
        if DUE_LABEL.search(folded):
            continue
        if DATE_LABEL.search(folded):
            return Found(day.isoformat(), certainty, line, line.text)
        if fallback is None:
            fallback = Found(day.isoformat(), certainty * 0.85, line, line.text)
    return fallback


def due_date(lines: list[Line], language: str = "en") -> Found | None:
    for line in lines:
        if DUE_LABEL.search(fold(line.text)):
            found = dates_in(line.text, language)
            if found:
                return Found(found[0][0].isoformat(), found[0][1], line, line.text)
    return None


# ---- numbers -------------------------------------------------------------------------------

PROGRAM = re.compile(r"(?<!\d)(\d{9})\s*-?\s*(rt|rp|rc)\s*-?\s*(\d{4})(?!\d)")
QST_NUMBER = re.compile(r"(?<!\d)(\d{10})\s*-?\s*tq\s*-?\s*(\d{4})(?!\d)")
BN_LABEL = re.compile(r"\b(bn|business\s+number|gst|hst|tps|tvh|neq)\b[^\d]{0,20}(\d{9})(?!\d)")


def luhn_ok(digits: str) -> bool:
    if not digits.isdigit() or set(digits) == {"0"}:
        return False
    total_sum = 0
    for position, character in enumerate(reversed(digits)):
        value = int(character)
        if position % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total_sum += value
    return total_sum % 10 == 0


def business_number(lines: list[Line]) -> Found | None:
    """The supplier's BN (9 digits) from its GST/HST program account or a labelled BN."""
    for line in lines:
        compact = re.sub(r"(?<=\d) (?=\d)", "", fold(line.text))
        for match in PROGRAM.finditer(compact):
            bn = match.group(1)
            if luhn_ok(bn):
                return Found(bn, 0.97, line, line.text)
            return Found(bn, 0.4, line, line.text)  # printed, but the check digit fails
        match_bn = BN_LABEL.search(compact)
        if match_bn and luhn_ok(match_bn.group(2)):
            return Found(match_bn.group(2), 0.85, line, line.text)
    return None


def qst_number(lines: list[Line]) -> Found | None:
    for line in lines:
        compact = re.sub(r"(?<=\d) (?=\d)", "", fold(line.text))
        match = QST_NUMBER.search(compact)
        if match:
            return Found(f"{match.group(1)}TQ{match.group(2)}", 0.95, line, line.text)
    return None


INVOICE_LABEL = re.compile(
    r"\b(invoice\s*(?:no\.?|number|num|#)?|inv\s*#|receipt\s*(?:no\.?|#|number)?|"
    r"bill\s*(?:no\.?|#)|n[o°]\s*(?:de\s+)?facture|numero\s+de\s+facture|facture\s*(?:no\.?|n[o°]|#)?|"
    r"transaction\s*(?:no\.?|#)?|order\s*#)\s*[:#]?\s*"
)
INVOICE_TOKEN = re.compile(r"([a-z]{0,6}[-/]?\d[\w\-/]{1,24})", re.IGNORECASE)


def invoice_number(lines: list[Line]) -> Found | None:
    for line in lines:
        text = clean(line.text)
        folded = fold(text)
        match = INVOICE_LABEL.search(folded)
        if match is None or DATE_LABEL.match(folded[match.end() :]):
            continue
        rest = text[match.end() :].strip(" :#")
        token = INVOICE_TOKEN.match(rest)
        if token is None:
            continue
        value = token.group(1).strip("-/").upper()
        if len(value) < 3 or dates_in(value):
            continue
        return Found(value, 0.92, line, line.text)
    return None


# ---- supplier, currency, signals -----------------------------------------------------------

NAME_STOP = re.compile(
    r"\b(invoice|facture|receipt|recu|date|total|tel|phone|www|http|gst|hst|tps|tvq|qst|bn|"
    r"page|bill\s+to|ship\s+to|client|customer)\b"
)


def supplier_name(lines: list[Line]) -> Found | None:
    for line in lines[:6]:
        text = line.text.strip()
        folded = fold(text)
        letters = sum(c.isalpha() for c in text)
        figures = sum(c.isdigit() for c in text)
        if letters < 3 or figures > letters / 3 or NAME_STOP.search(folded):
            continue
        if re.match(r"^\d", text):
            continue  # an address
        return Found(" ".join(text.split()), 0.8, line, line.text)
    return None


CURRENCIES = (
    ("USD", re.compile(r"\b(usd|us\$|us\s+dollars?|\$\s*us)\b|us\$")),
    ("EUR", re.compile(r"\b(eur|euros?)\b|€")),
    ("GBP", re.compile(r"\b(gbp)\b|£")),
)


def currency(lines: list[Line]) -> Found:
    for line in lines:
        folded = fold(line.text)
        for code, pattern in CURRENCIES:
            if pattern.search(folded):
                return Found(code, 0.9, line, line.text)
    return Found("CAD", 0.9)


PROVINCE = re.compile(r"\b(ON|QC|BC|AB|MB|SK|NS|NB|NL|PE|YT|NT|NU)\b(?:\s+[A-Z]\d[A-Z])?")


def province(lines: list[Line]) -> Found | None:
    """The supplier's province from its address in the header (``Toronto ON M5E 1E5``)."""
    for line in lines[:8]:
        match = PROVINCE.search(line.text)
        if match and not re.search(r"\d{9}", line.text):
            return Found(match.group(1), 0.85, line, line.text)
    return None


CREDIT = re.compile(
    r"\b(credit\s+note|credit\s+memo|note\s+de\s+credit|avoir|refund|remboursement)\b"
)


def signals(lines: list[Line], total_found: Found | None) -> list[str]:
    notes = []
    text = fold(" ".join(line.text for line in lines))
    if CREDIT.search(text) or (total_found and total_found.value.startswith("-")):
        notes.append("credit_note")
    numbers = {found.value for line in lines if (found := invoice_number([line])) is not None}
    totals = sum(
        1
        for line in lines
        if labelled_amount(line, TOTAL) is not None
        and not SUBTOTAL.search(fold(line.text))
        and not NOT_TOTAL.search(fold(line.text))
    )
    if len(numbers) > 1 or totals > 2:
        notes.append("several_invoices")
    return notes


def item_lines(lines: list[Line], stop_at: Line | None) -> list[dict[str, str]]:
    """Lines between the header and the subtotal that end in one amount: ``{description,
    amount}``."""
    out: list[dict[str, str]] = []
    for line in lines:
        if stop_at is not None and line is stop_at:
            break
        text = clean(line.text)
        folded = fold(text)
        if (
            TOTAL.search(folded)
            or SUBTOTAL.search(folded)
            or any(p.search(folded) for _k, p in TAXES)
            or DATE_LIKE.search(text)
        ):
            continue
        found = amounts(text)
        if len(found) != 1:
            continue
        description = AMOUNT.sub("", RATE.sub("", text)).strip(" $:-")
        if len(description) < 2:
            continue
        out.append({"description": description[:200], "amount": money(found[0])})
    return out[:50]


def language(lines: list[Line]) -> str:
    """``fr`` when French tax or field words outnumber English ones."""
    text = fold(" ".join(line.text for line in lines))
    french = len(re.findall(r"\b(tps|tvq|tvh|facture|sous-total|merci|taxes|le|de|rue)\b", text))
    english = len(re.findall(r"\b(gst|hst|qst|pst|invoice|subtotal|thank|receipt|the|st)\b", text))
    return "fr" if french > english else "en"

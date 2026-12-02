"""Generate the labelled synthetic receipt and bill set of E-05 (T05 engine tests, T18 accuracy).

    python tools/capture_fixtures.py            # writes tests/fixtures/capture/
    python tools/capture_fixtures.py --check    # regenerates in memory, fails if labels differ

Every document is made from a seeded random generator, so the set is reproducible: 70 documents,
half English, half French, from 14 Canadian suppliers in 7 provinces —

- 14 **text PDFs** (invoice layout, Helvetica) and 10 **text PDFs** (narrow till receipt,
  Courier): pdfplumber reads their text layer;
- 12 **scanned PDFs** (an image of a receipt, no text layer) and 12 **PNG scans** (3 of them turned
  90° or 180°): Tesseract reads them after rotation detection;
- 12 **JPEG photos**, skewed 2°–6° with uneven lighting: Tesseract after deskew;
- 10 **poor JPEG photos** (E-05-T18): three-quarter size, skewed 6°–9°, speckle noise, blur and
  low JPEG quality — the hard cases the accuracy report keeps separately.

``labels.json`` holds, per file, the true value of every field the document prints (supplier
name, BN, invoice number, date ISO, currency, subtotal, GST / HST / QST / PST, tax total, total) and
its language and province. Everything is synthetic (no real receipts, no personal data); BNs pass
the CRA check digit but belong to nobody known. Fonts: DejaVu (fonts-dejavu-core).
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import random
import sys
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "capture"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
CENT = Decimal("0.01")
#: PDF dates of the scanned PDFs: fixed, so regenerating gives the same bytes.
FIXED_TIME = dt.datetime(2026, 12, 2, tzinfo=dt.UTC).utctimetuple()

#: (name, province, language, kind of business)
SUPPLIERS: tuple[tuple[str, str, str, str], ...] = (
    ("Staples Canada ULC", "ON", "en", "office"),
    ("Bureau en Gros", "QC", "fr", "office"),
    ("Tim Hortons", "ON", "en", "food"),
    ("Home Depot of Canada Inc.", "AB", "en", "hardware"),
    ("London Drugs Limited", "BC", "en", "pharmacy"),
    ("Pharmaprix", "QC", "fr", "pharmacy"),
    ("Rona inc.", "QC", "fr", "hardware"),
    ("Sobeys Atlantic", "NB", "en", "food"),
    ("Petro-Canada", "MB", "en", "fuel"),
    ("Rogers Communications", "ON", "en", "telecom"),
    ("Hydro-Québec", "QC", "fr", "utility"),
    ("Dollarama", "ON", "en", "office"),
    ("Librairie Raffin", "QC", "fr", "office"),
    ("Imprimerie Lemieux", "QC", "fr", "office"),
)

#: Province → (GST, HST, provincial tax kind, provincial rate) in force in 2026.
RATES: dict[str, tuple[Decimal, Decimal, str, Decimal]] = {
    "ON": (Decimal("0"), Decimal("13"), "", Decimal("0")),
    "NB": (Decimal("0"), Decimal("15"), "", Decimal("0")),
    "AB": (Decimal("5"), Decimal("0"), "", Decimal("0")),
    "QC": (Decimal("5"), Decimal("0"), "qst", Decimal("9.975")),
    "BC": (Decimal("5"), Decimal("0"), "pst", Decimal("7")),
    "MB": (Decimal("5"), Decimal("0"), "pst", Decimal("7")),
}

ITEMS = {
    "office": [
        ("Printer paper, 5 reams", "Papier, 5 rames"),
        ("Toner cartridge", "Cartouche"),
        ("Pens, box of 12", "Stylos, boite de 12"),
        ("Binders", "Reliures"),
        ("USB drive 64 GB", "Cle USB 64 Go"),
    ],
    "food": [
        ("Coffee, large", "Cafe, grand"),
        ("Breakfast sandwich", "Sandwich dejeuner"),
        ("Muffin", "Muffin"),
        ("Catering tray", "Plateau traiteur"),
    ],
    "hardware": [
        ("Lumber 2x4", "Bois 2x4"),
        ("Screws, 100", "Vis, 100"),
        ("Paint, 3.78 L", "Peinture 3,78 L"),
        ("Drill bits", "Meches"),
    ],
    "pharmacy": [
        ("First aid kit", "Trousse de secours"),
        ("Hand sanitizer", "Desinfectant"),
        ("Batteries AA", "Piles AA"),
    ],
    "fuel": [("Regular fuel", "Essence ordinaire"), ("Car wash", "Lave-auto")],
    "telecom": [("Monthly plan", "Forfait mensuel"), ("Data add-on", "Option donnees")],
    "utility": [("Electricity", "Electricite"), ("Service charge", "Frais de service")],
}

MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_FR = [
    "janvier",
    "fevrier",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "aout",
    "septembre",
    "octobre",
    "novembre",
    "decembre",
]


def luhn_bn(rng: random.Random) -> str:
    """A 9-digit Business Number with a valid CRA (Luhn) check digit."""
    while True:
        body = [rng.randint(1, 9)] + [rng.randint(0, 9) for _ in range(7)]
        for check in range(10):
            digits = [*body, check]
            total = 0
            for position, value in enumerate(reversed(digits)):
                if position % 2 == 1:
                    value *= 2
                    if value > 9:
                        value -= 9
                total += value
            if total % 10 == 0:
                return "".join(map(str, digits))


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def money(value: Decimal, lang: str) -> str:
    text = f"{value:,.2f}"
    if lang == "fr":
        return text.replace(",", " ").replace(".", ",") + " $"
    return "$" + text


def date_text(day: dt.date, lang: str, style: int) -> str:
    if lang == "fr":
        return [
            f"{day.day} {MONTHS_FR[day.month - 1]} {day.year}",
            day.isoformat(),
            f"{day.day:02d}/{day.month:02d}/{day.year}",
        ][style % 3]
    return [
        f"{MONTHS_EN[day.month - 1]} {day.day}, {day.year}",
        day.isoformat(),
        f"{day.day} {MONTHS_EN[day.month - 1]} {day.year}",
    ][style % 3]


@dataclass
class Receipt:
    name: str
    lang: str
    province: str
    supplier: str
    bn: str
    number: str
    date: dt.date
    lines: list[tuple[str, Decimal]]
    gst: Decimal
    hst: Decimal
    qst: Decimal
    pst: Decimal
    style: int
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def subtotal(self) -> Decimal:
        return sum((amount for _, amount in self.lines), Decimal("0"))

    @property
    def tax_total(self) -> Decimal:
        return self.gst + self.hst + self.qst + self.pst

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.tax_total

    def label(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "language": self.lang,
            "province": self.province,
            "supplier_name": self.supplier,
            "supplier_bn": self.bn,
            "invoice_number": self.number,
            "date": self.date.isoformat(),
            "currency": "CAD",
            "subtotal": f"{self.subtotal:.2f}",
            "tax_total": f"{self.tax_total:.2f}",
            "total": f"{self.total:.2f}",
        }
        for key in ("gst", "hst", "qst", "pst"):
            value = getattr(self, key)
            if value:
                out[key] = f"{value:.2f}"
        return out

    # ---- the printed text ----------------------------------------------------------------

    def text_lines(self, width: int = 40) -> list[tuple[str, str]]:
        """(left, right) pairs of the printed receipt, top to bottom."""
        fr = self.lang == "fr"
        program = ["RT0001", " RT 0001", "RT 0001"][self.style % 3]
        gst_label = (
            ["TPS/TVH", "No TPS", "TPS"][self.style % 3]
            if fr
            else (["GST/HST No", "HST #", "GST Reg"][self.style % 3])
        )
        number_label = (
            ["Facture no", "No de facture", "Facture"][self.style % 3]
            if fr
            else ["Invoice #", "Invoice No.", "Receipt #"][self.style % 3]
        )
        date_label = "Date" if self.style % 2 == 0 else ("Le" if fr else "Date:")
        rows: list[tuple[str, str]] = [
            (self.supplier.upper() if self.style % 2 else self.supplier, ""),
            (self.extra["address"], ""),
            (f"{gst_label}: {self.bn}{program}", ""),
        ]
        if self.qst:
            rows.append((f"TVQ: {self.extra['qst_no']}", ""))
        rows += [
            ("", ""),
            (f"{number_label} {self.number}", ""),
            (f"{date_label} {date_text(self.date, self.lang, self.style)}", ""),
            ("", ""),
        ]
        for text, amount in self.lines:
            rows.append((text, money(amount, self.lang)))
        rows.append(("", ""))
        rows.append(("Sous-total" if fr else "Subtotal", money(self.subtotal, self.lang)))
        if self.hst:
            rate = RATES[self.province][1]
            rows.append((f"{'TVH' if fr else 'HST'} {rate:g} %", money(self.hst, self.lang)))
        if self.gst:
            rows.append((f"{'TPS' if fr else 'GST'} 5 %", money(self.gst, self.lang)))
        if self.qst:
            rows.append(("TVQ 9,975 %" if fr else "QST 9.975%", money(self.qst, self.lang)))
        if self.pst:
            label = "RST 7%" if self.province == "MB" else "PST 7%"
            rows.append((label, money(self.pst, self.lang)))
        rows.append(("TOTAL", money(self.total, self.lang)))
        rows += [("", ""), ("Merci!" if fr else "Thank you!", "")]
        return rows


def make_receipt(rng: random.Random, index: int, lang_pref: str) -> Receipt:
    candidates = [s for s in SUPPLIERS if s[2] == lang_pref]
    supplier, province, lang, kind = candidates[index % len(candidates)]
    gst_rate, hst_rate, prov_kind, prov_rate = RATES[province]
    lines = []
    for _ in range(rng.randint(1, 4)):
        en, fr = rng.choice(ITEMS[kind])
        amount = Decimal(rng.randint(150, 48000)) / 100
        lines.append((fr if lang == "fr" else en, amount))
    sub = sum((a for _, a in lines), Decimal("0"))
    gst = cents(sub * gst_rate / 100)
    hst = cents(sub * hst_rate / 100)
    qst = cents(sub * prov_rate / 100) if prov_kind == "qst" else Decimal("0")
    pst = cents(sub * prov_rate / 100) if prov_kind == "pst" else Decimal("0")
    day = dt.date(2026, 1, 1) + dt.timedelta(days=rng.randint(0, 330))
    prefix = rng.choice(["INV-", "F-", "", "A"])
    number = f"{prefix}{rng.randint(1000, 99999)}"
    street = rng.randint(10, 9800)
    city = {
        "ON": "Toronto ON",
        "QC": "Montreal QC",
        "AB": "Calgary AB",
        "BC": "Vancouver BC",
        "NB": "Moncton NB",
        "MB": "Winnipeg MB",
    }[province]
    return Receipt(
        name="",
        lang=lang,
        province=province,
        supplier=supplier,
        bn=luhn_bn(rng),
        number=number,
        date=day,
        lines=lines,
        gst=gst,
        hst=hst,
        qst=qst,
        pst=pst,
        style=rng.randint(0, 5),
        extra={
            "address": f"{street} {'rue Principale' if lang == 'fr' else 'Main St'}, {city}",
            "qst_no": f"{rng.randint(10**9, 10**10 - 1)}TQ0001",
        },
    )


# ---- writers -------------------------------------------------------------------------------


def _pdf_escape(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def text_pdf(receipt: Receipt, layout: str) -> bytes:
    """A one-page PDF with a real text layer (base-14 fonts, WinAnsi), no font embedded."""
    rows = receipt.text_lines()
    if layout == "invoice":
        width, height, font, size, left, right = 612, 792, b"Helvetica", 11, 72, 420
    else:
        width, height, font, size, left, right = 260, 60 + 16 * len(rows), b"Courier", 9, 14, 150
    stream = io.BytesIO()
    y = height - 50
    for text, amount in rows:
        if text:
            stream.write(
                b"BT /F1 %d Tf %d %d Td (" % (size, left, y) + _pdf_escape(text) + b") Tj ET\n"
            )
        if amount:
            stream.write(
                b"BT /F1 %d Tf %d %d Td (" % (size, right, y) + _pdf_escape(amount) + b") Tj ET\n"
            )
        y -= 16 if layout == "invoice" else 14
    content = stream.getvalue()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] " % (width, height)
        + b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /" + font + b" /Encoding /WinAnsiEncoding >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    )
    return out.getvalue()


def receipt_image(receipt: Receipt, *, columns: int = 34) -> Image.Image:
    font = ImageFont.truetype(str(FONT_DIR / "DejaVuSansMono.ttf"), 26)
    rows = receipt.text_lines()
    char = font.getbbox("M")[2]
    width = int(char * columns + 80)
    height = 60 + 40 * len(rows)
    image = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(image)
    y = 30
    for text, amount in rows:
        if text:
            draw.text((40, y), text[:columns], font=font, fill=0)
        if amount:
            draw.text((width - 40 - font.getlength(amount), y), amount, font=font, fill=0)
        y += 40
    return image


def scan_png(image: Image.Image, turn: int) -> bytes:
    if turn:
        image = image.rotate(turn, expand=True, fillcolor=255)
    out = io.BytesIO()
    image.convert("1", dither=Image.Dither.NONE).save(out, "PNG", optimize=True)
    return out.getvalue()


def scan_pdf(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.convert("1", dither=Image.Dither.NONE).save(
        out, "PDF", resolution=200, creationDate=FIXED_TIME, modDate=FIXED_TIME
    )
    return out.getvalue()


def photo_jpeg(image: Image.Image, rng: random.Random) -> bytes:
    angle = rng.choice([-1, 1]) * rng.uniform(2.0, 6.0)
    tilted = image.rotate(angle, expand=True, fillcolor=235, resample=Image.Resampling.BICUBIC)
    # uneven lighting: a soft horizontal gradient, then a little blur (camera)
    gradient = Image.linear_gradient("L").resize(tilted.size).point(lambda v: 200 + v // 5)
    lit = Image.composite(tilted, gradient, tilted.point(lambda v: 255 if v < 128 else 0))
    lit = lit.filter(ImageFilter.GaussianBlur(0.6))
    out = io.BytesIO()
    lit.save(out, "JPEG", quality=55, optimize=True)
    return out.getvalue()


def hard_photo_jpeg(image: Image.Image, rng: random.Random) -> bytes:
    """A poor phone photo: smaller, stronger skew (6°–9°), blur, speckle noise, low JPEG quality."""
    small = image.resize((image.width * 3 // 4, image.height * 3 // 4), Image.Resampling.BILINEAR)
    angle = rng.choice([-1, 1]) * rng.uniform(6.0, 9.0)
    tilted = small.rotate(angle, expand=True, fillcolor=225, resample=Image.Resampling.BICUBIC)
    noise = Image.effect_noise(tilted.size, 28).point(lambda v: v - 128)
    noisy = Image.blend(tilted, Image.merge("L", [noise]), 0.12)
    blurred = noisy.filter(ImageFilter.GaussianBlur(1.1))
    out = io.BytesIO()
    blurred.save(out, "JPEG", quality=35, optimize=True)
    return out.getvalue()


def generate() -> tuple[dict[str, bytes], dict[str, Any]]:
    rng = random.Random(20261202)  # noqa: S311 — reproducible synthetic data, not security
    files: dict[str, bytes] = {}
    labels: dict[str, Any] = {}
    plan = (
        [("invoice", "pdf")] * 14
        + [("till", "pdf")] * 10
        + [("scan", "pdf")] * 12
        + [("scan", "png")] * 12
        + [("photo", "jpg")] * 12
        + [("hard", "jpg")] * 10
    )
    turns = {40: 90, 44: 180, 47: 270}
    for index, (kind, extension) in enumerate(plan):
        lang = "fr" if index % 2 else "en"
        receipt = make_receipt(rng, index // 2, lang)
        name = f"{index + 1:02d}-{kind}-{lang}.{extension}"
        if kind in ("invoice", "till"):
            data = text_pdf(receipt, kind)
        elif extension == "pdf":
            data = scan_pdf(receipt_image(receipt))
        elif extension == "png":
            data = scan_png(receipt_image(receipt), turns.get(index, 0))
        elif kind == "hard":
            data = hard_photo_jpeg(receipt_image(receipt), rng)
        else:
            data = photo_jpeg(receipt_image(receipt), rng)
        files[name] = data
        labels[name] = {"kind": kind, **receipt.label()}
        if index in turns:
            labels[name]["rotated"] = turns[index]
    return files, labels


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if the committed labels differ")
    args = parser.parse_args(argv)
    files, labels = generate()
    text = json.dumps(labels, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if args.check:
        current = (OUT / "labels.json").read_text(encoding="utf-8")
        if current != text:
            print(
                "tests/fixtures/capture/labels.json is out of date: run tools/capture_fixtures.py"
            )
            return 1
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (OUT / name).write_bytes(data)
    (OUT / "labels.json").write_text(text, encoding="utf-8")
    total = sum(len(d) for d in files.values())
    print(f"{len(files)} documents, {total / 1024:.0f} KB in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""QR codes of pay links (D-08-T04, [EXTRA E7]) — drawn as inline SVG, nothing fetched.

``qr_matrix(url)`` → the module matrix (``True`` = dark) with its 4-module quiet zone: one
byte-mode segment, error correction **M** (15 % of the code can be damaged — a creased or
smudged print still scans), the smallest version that fits. ``qr_svg(url, size)`` → an ``<svg>``
of that matrix: one ``<path>`` of unit squares on a white background, ``crispEdges``, the given
CSS size (``1.1in`` on the invoice PDF). The PDF renderer (WeasyPrint) draws inline SVG as vector
paths, so the code stays sharp at any print resolution.
"""

from __future__ import annotations

from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

QUIET_ZONE = 4


def qr_matrix(url: str) -> list[list[bool]]:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M

    code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=QUIET_ZONE, box_size=1)
    code.add_data(url, optimize=0)  # one byte segment: the URL as written
    code.make(fit=True)
    return [[bool(cell) for cell in row] for row in code.get_matrix()]


def qr_svg(url: str, size: str = "1.1in", label: str = "") -> SafeString:
    matrix = qr_matrix(url)
    count = len(matrix)
    path = "".join(
        f"M{x} {y}h1v1h-1z" for y, row in enumerate(matrix) for x, dark in enumerate(row) if dark
    )
    title = f"<title>{escape(label)}</title>" if label else ""
    return mark_safe(  # noqa: S308 - built here from numbers; the label is escaped
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {count} {count}" '
        f'width="{size}" height="{size}" shape-rendering="crispEdges" role="img" '
        f'class="pay-qr" data-modules="{count}">{title}'
        f'<rect width="{count}" height="{count}" fill="#FFFFFF"/>'
        f'<path d="{path}" fill="#000000"/></svg>'
    )

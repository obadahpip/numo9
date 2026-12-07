"""SMS segment budget (X-02-T42): GSM-7 or UCS-2, single or multipart.

An SMS is sent in GSM-7 when every character is in the GSM 03.38 alphabet (basic set, plus the
extension set at two septets each). Otherwise it goes in UCS-2. French text nearly always needs
UCS-2: the alphabet has é è à ù but not â ê î ô û ç ë ï, nor the ’ apostrophe or the no-break
space.

==========  ============  ===========================
encoding    one segment   each part of a multipart
==========  ============  ===========================
GSM-7       160           153 (7 septets for the UDH)
UCS-2       70            67
==========  ============  ===========================

``measure(text)`` → ``Budget(encoding, units, segments)``. ``fit(text, link, max_segments)``
keeps the link whole and shortens the words before it (ending with "…") until the message fits
``max_segments``. The house rule for reminders is one segment when it fits, otherwise multipart
with at most ``MAX_SEGMENTS`` parts. WhatsApp has no segments; the same text is sent there.
"""

from __future__ import annotations

from dataclasses import dataclass

GSM_BASIC = (
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\x1bÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM_EXTENDED = "^{}\\[~]|€\f"
SINGLE = {"gsm7": 160, "ucs2": 70}
PART = {"gsm7": 153, "ucs2": 67}
#: Reminders: never more than three parts (201 UCS-2 characters).
MAX_SEGMENTS = 3
ELLIPSIS = "…"


@dataclass(frozen=True)
class Budget:
    encoding: str  # gsm7 | ucs2
    units: int  # septets (GSM-7) or UTF-16 code units (UCS-2)
    segments: int

    @property
    def single(self) -> bool:
        return self.segments == 1


def encoding_of(text: str) -> str:
    allowed = set(GSM_BASIC) | set(GSM_EXTENDED)
    return "gsm7" if all(ch in allowed for ch in text) else "ucs2"


def units_of(text: str, encoding: str) -> int:
    if encoding == "gsm7":
        return sum(2 if ch in GSM_EXTENDED else 1 for ch in text)
    return len(text.encode("utf-16-le")) // 2


def measure(text: str) -> Budget:
    encoding = encoding_of(text)
    units = units_of(text, encoding)
    if units <= SINGLE[encoding]:
        return Budget(encoding, units, 1 if units else 0)
    return Budget(encoding, units, -(-units // PART[encoding]))


def fit(text: str, link: str = "", max_segments: int = MAX_SEGMENTS) -> str:
    """``text`` then the link, in at most ``max_segments`` parts. The link is never cut. The
    text is shortened at a word boundary and ends with "…" when it has to be."""
    tail = f" {link}" if link else ""
    whole = f"{text}{tail}"
    if measure(whole).segments <= max_segments:
        return whole
    for length in range(len(text) - 1, -1, -1):
        cut = text[:length]
        if " " in cut.strip() and length < len(text) and text[length] != " ":
            cut = cut[: cut.rstrip().rfind(" ")]  # a word boundary when there is one
        candidate = cut.rstrip(" ,;:.\u00a0") + ELLIPSIS + tail
        if measure(candidate).segments <= max_segments:
            return candidate
    return link

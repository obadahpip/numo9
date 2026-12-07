"""One-line email text (subjects) that keeps French no-break spaces (X-02-T40).

``" ".join(text.split())`` also splits on U+00A0 and U+202F, so « Rappel : » became
« Rappel : » with a plain space that can break the line before the colon. ``one_line`` collapses
the ordinary and line-breaking whitespace only. It still removes every CR/LF and Unicode line
separator, so a subject can never inject a header.
"""

from __future__ import annotations

import re

_BREAKING = re.compile(r"[ \t\n\r\f\v\x1c-\x1f\x85  ]+")


def one_line(text: str) -> str:
    return _BREAKING.sub(" ", text).strip()

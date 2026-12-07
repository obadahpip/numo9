"""Direction-agnostic styling check (X-01-T21, ADR-0021 RTL-readiness, Gap #61).

Tailwind utilities that name a physical side (``ml-2``, ``pr-4``, ``left-0``, ``text-right``,
``border-l``, ``rounded-r``…) break when a right-to-left locale (``ar``) arrives; their logical
equivalents (``ms-2``, ``pe-4``, ``start-0``, ``text-end``, ``border-s``, ``rounded-e``) don't.
CSS files are checked by stylelint (``stylelint-use-logical``, ``pnpm lint:css``); this script
checks class names in TS/TSX source.

Ratchet: the counts per file that existed when the check was introduced are recorded in
``logical_css_baseline.json``; a file may only go down. A new file, or more physical classes in
a file, fails with the class, the file and the logical replacement. Lower counts are reported so
the baseline can be tightened (``--update``).

    python tools/ci/check_logical_css.py                 # check (exit 1 on a regression)
    python tools/ci/check_logical_css.py --update        # rewrite the baseline
    python tools/ci/check_logical_css.py --report        # every remaining class, per file
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ("frontend/src", "packages/ui/src", "packages/i18n-format/src")
BASELINE = Path(__file__).with_name("logical_css_baseline.json")

# A Tailwind class token (with optional variants: md:, hover:, rtl:, …).
_CLASS = r"(?<![\w-])(?:[a-z0-9-]+:)*(?P<cls>{})(?![\w-])"
PHYSICAL = {
    r"-?m[lr]-(?:\d+(?:\.\d+)?|px|auto|\[[^\]\s]+\])": "ms-* / me-*",
    r"p[lr]-(?:\d+(?:\.\d+)?|px|\[[^\]\s]+\])": "ps-* / pe-*",
    r"-?(?:left|right)-(?:\d+(?:\.\d+)?|px|full|auto|1/2|\[[^\]\s]+\])": "start-* / end-*",
    r"text-(?:left|right)": "text-start / text-end",
    r"border-[lr](?:-(?:\[[^\]\s]+\]|[a-z0-9-]+))?": "border-s / border-e",
    r"rounded-[lr](?:-(?:sm|md|lg|xl|2xl|full|none))?": "rounded-s / rounded-e",
    r"rounded-(?:tl|tr|bl|br)(?:-(?:sm|md|lg|xl|2xl|full|none))?": "rounded-ss / -se / -es / -ee",
    r"float-(?:left|right)": "float-start / float-end",
    r"scroll-[mp][lr]-\d+": "scroll-ms / -me / -ps / -pe",
}
PATTERNS = [(re.compile(_CLASS.format(rx)), advice) for rx, advice in PHYSICAL.items()]
# Class strings: className="…", cn("…", '…'), template literals, cva/tw constants.
_STRING = re.compile(r'"([^"\n]*)"|\'([^\'\n]*)\'|`([^`]*)`')


def scan_text(text: str) -> list[tuple[str, str]]:
    """``(class, advice)`` of every physical-side utility in string literals of ``text``."""
    found: list[tuple[str, str]] = []
    for match in _STRING.finditer(text):
        literal = next(group for group in match.groups() if group is not None)
        if " " not in literal and not re.fullmatch(r"[a-z0-9:\-\[\]/.]+", literal):
            continue  # not a class list (a sentence without spaces, a URL, …)
        for pattern, advice in PATTERNS:
            for hit in pattern.finditer(literal):
                found.append((hit.group("cls"), advice))
    return found


# Mechanical replacements (identical rendering in left-to-right, correct in right-to-left).
FIXES = [
    (r"(-?)m([lr])-", lambda m: f"{m.group(1)}m{'s' if m.group(2) == 'l' else 'e'}-"),
    (r"p([lr])-", lambda m: f"p{'s' if m.group(1) == 'l' else 'e'}-"),
    (r"(-?)(left|right)-", lambda m: f"{m.group(1)}{'start' if m.group(2) == 'left' else 'end'}-"),
    (r"text-(left|right)", lambda m: f"text-{'start' if m.group(1) == 'left' else 'end'}"),
    (r"border-([lr])\b", lambda m: f"border-{'s' if m.group(1) == 'l' else 'e'}"),
    (r"border-([lr])-", lambda m: f"border-{'s' if m.group(1) == 'l' else 'e'}-"),
    (r"rounded-([lr])\b", lambda m: f"rounded-{'s' if m.group(1) == 'l' else 'e'}"),
    (r"rounded-([lr])-", lambda m: f"rounded-{'s' if m.group(1) == 'l' else 'e'}-"),
    (r"float-(left|right)", lambda m: f"float-{'start' if m.group(1) == 'left' else 'end'}"),
]


def fix_text(text: str) -> str:
    """Replace physical-side utilities by their logical equivalents inside class strings."""

    def fix_literal(match: re.Match[str]) -> str:
        literal = match.group(0)
        for pattern, _advice in PATTERNS:

            def swap(hit: re.Match[str]) -> str:
                token = hit.group(0)
                cls = hit.group("cls")
                fixed = cls
                for rx, repl in FIXES:
                    fixed = re.sub(rf"^{rx}", repl, fixed)
                return token[: len(token) - len(cls)] + fixed

            literal = pattern.sub(swap, literal)
        return literal

    return _STRING.sub(fix_literal, text)


def scan(root: Path = ROOT) -> dict[str, list[tuple[str, str]]]:
    result: dict[str, list[tuple[str, str]]] = {}
    for base in SOURCES:
        for path in sorted((root / base).rglob("*.ts*")):
            if (
                path.suffix not in (".ts", ".tsx")
                or ".test." in path.name
                or ".stories." in path.name
            ):
                continue
            hits = scan_text(path.read_text(encoding="utf-8"))
            if hits:
                result[path.relative_to(root).as_posix()] = hits
    return result


def check(found: dict[str, list[tuple[str, str]]], baseline: dict[str, int]) -> list[str]:
    errors = []
    for path, hits in sorted(found.items()):
        allowed = baseline.get(path, 0)
        if len(hits) > allowed:
            classes = Counter(cls for cls, _ in hits)
            advice = dict(hits)
            listed = ", ".join(f"{cls} → {advice[cls]}" for cls in sorted(classes))
            errors.append(
                f"{path}: {len(hits)} physical-side class(es), {allowed} allowed — use logical "
                f"utilities: {listed}"
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument(
        "--fix", type=Path, nargs="+", help="rewrite these files to logical classes"
    )
    args = parser.parse_args(argv)
    if args.fix:
        for path in args.fix:
            path.write_text(fix_text(path.read_text(encoding="utf-8")), encoding="utf-8")
    found = scan()
    counts = {path: len(hits) for path, hits in found.items()}
    if args.update:
        BASELINE.write_text(json.dumps(counts, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"baseline: {sum(counts.values())} class(es) in {len(counts)} file(s)")
        return 0
    if args.report:
        for path, hits in found.items():
            print(f"{path}: {', '.join(sorted({c for c, _ in hits}))}")
    baseline = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}
    errors = check(found, baseline)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    lower = [p for p, n in baseline.items() if counts.get(p, 0) < n]
    if lower:
        print(f"note: {len(lower)} file(s) below the baseline — run with --update to tighten")
    total = sum(counts.values())
    print(f"check_logical_css: {total} physical-side class(es) in {len(counts)} file(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

"""A small QR decoder for the tests (D-08-T04): module matrix → text.

Reads an error-free code (what Numo9 draws, not a photo): format information (error-correction
level and mask, matched against the 32 BCH codes), the data modules in the standard zig-zag order
skipping the function patterns (finders, separators, timing, alignment, version information,
dark module), unmasks them, de-interleaves the Reed–Solomon blocks (block sizes from the
standard table, ``qrcode.base.rs_blocks``) and parses numeric, alphanumeric and byte segments.
Error correction itself is not needed (the code isn't damaged); a wrong module makes the decode
fail or give another text — which is what the test checks against.

``matrix_from_svg(svg)`` rebuilds the matrix from Numo9's SVG (``M<x> <y>h1v1h-1z`` squares,
quiet zone included); ``decode(matrix)`` expects the matrix **without** the quiet zone —
``strip_quiet_zone`` removes it.
"""

from __future__ import annotations

import re

ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
EC_BITS = {1: "L", 0: "M", 3: "Q", 2: "H"}


def matrix_from_svg(svg: str) -> list[list[bool]]:
    size = int(re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).group(1))  # type: ignore[union-attr]
    grid = [[False] * size for _ in range(size)]
    for x, y in re.findall(r"M(\d+) (\d+)h1v1h-1z", svg):
        grid[int(y)][int(x)] = True
    return grid


def strip_quiet_zone(grid: list[list[bool]]) -> list[list[bool]]:
    rows = [i for i, row in enumerate(grid) if any(row)]
    cols = [j for j in range(len(grid)) if any(row[j] for row in grid)]
    return [row[cols[0] : cols[-1] + 1] for row in grid[rows[0] : rows[-1] + 1]]


def _format(grid: list[list[bool]]) -> tuple[int, int]:
    from qrcode.util import BCH_type_info

    n = len(grid)
    bits = 0
    for i in range(15):  # the vertical copy, as qrcode places it
        row = i if i < 6 else (i + 1 if i < 8 else n - 15 + i)
        bits |= int(grid[row][8]) << i
    best = min(
        (
            (bin(BCH_type_info((ec << 3) | mask) ^ bits).count("1"), ec, mask)
            for ec in range(4)
            for mask in range(8)
        ),
    )
    if best[0] > 3:
        raise ValueError("no format information")
    return best[1], best[2]


def _function_modules(n: int, version: int) -> list[list[bool]]:
    from qrcode.util import pattern_position

    f = [[False] * n for _ in range(n)]

    def mark(r0: int, c0: int, h: int, w: int) -> None:
        for r in range(max(r0, 0), min(r0 + h, n)):
            for c in range(max(c0, 0), min(c0 + w, n)):
                f[r][c] = True

    mark(0, 0, 9, 9)
    mark(0, n - 8, 9, 8)
    mark(n - 8, 0, 8, 9)
    mark(6, 0, 1, n)
    mark(0, 6, n, 1)
    positions = pattern_position(version)
    for r in positions:
        for c in positions:
            corner = (r < 9 and c < 9) or (r < 9 and c > n - 10) or (r > n - 10 and c < 9)
            if corner:  # overlaps a finder pattern: not drawn
                continue
            mark(r - 2, c - 2, 5, 5)
    if version >= 7:
        mark(0, n - 11, 6, 3)
        mark(n - 11, 0, 3, 6)
    return f


def decode(grid: list[list[bool]]) -> str:
    from qrcode.base import rs_blocks
    from qrcode.util import mask_func

    n = len(grid)
    version = (n - 17) // 4
    if n != 17 + 4 * version or version < 1:
        raise ValueError("not a QR matrix")
    ec, mask = _format(grid)
    invert = mask_func(mask)
    function = _function_modules(n, version)
    bits: list[int] = []
    col, upward = n - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if upward else range(n)
        for r in rows:
            for c in (col, col - 1):
                if not function[r][c]:
                    bits.append(int(grid[r][c]) ^ int(bool(invert(r, c))))
        upward = not upward
        col -= 2
    codewords = [int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, len(bits) - 7, 8)]
    blocks = rs_blocks(version, ec)
    data: list[list[int]] = [[] for _ in blocks]
    index = 0
    for i in range(max(b.data_count for b in blocks)):
        for k, block in enumerate(blocks):
            if i < block.data_count:
                data[k].append(codewords[index])
                index += 1
    stream = "".join(f"{byte:08b}" for block in data for byte in block)
    return _segments(stream, version)


def _segments(stream: str, version: int) -> str:
    out: list[str] = []
    pos = 0

    def take(count: int) -> int:
        nonlocal pos
        value = int(stream[pos : pos + count], 2)
        pos += count
        return value

    while pos + 4 <= len(stream):
        mode = take(4)
        if mode == 0:
            break
        if mode == 4:
            length = take(8 if version < 10 else 16)
            out.append(bytes(take(8) for _ in range(length)).decode("utf-8"))
        elif mode == 2:
            length = take(9 if version < 10 else 11)
            chars = []
            for _ in range(length // 2):
                value = take(11)
                chars += [ALNUM[value // 45], ALNUM[value % 45]]
            if length % 2:
                chars.append(ALNUM[take(6)])
            out.append("".join(chars))
        elif mode == 1:
            length = take(10 if version < 10 else 12)
            digits = ""
            while length >= 3:
                digits += f"{take(10):03d}"
                length -= 3
            if length == 2:
                digits += f"{take(7):02d}"
            elif length == 1:
                digits += str(take(4))
            out.append(digits)
        else:
            raise ValueError(f"unsupported mode {mode}")
    return "".join(out)

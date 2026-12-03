"""Tokenizer and Pratt parser (spec §2) → an AST of plain dataclasses."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Union

from .values import ERROR_LITERALS


class ParseError(Exception):
    """The formula can't be read (→ ``#ERROR!``)."""


@dataclass(frozen=True)
class Num:
    value: float


@dataclass(frozen=True)
class Str:
    value: str


@dataclass(frozen=True)
class Bool:
    value: bool


@dataclass(frozen=True)
class Err:
    code: str


@dataclass(frozen=True)
class Empty:
    """An omitted argument: ``IF(A1,,1)``."""


@dataclass(frozen=True)
class Ref:
    sheet: str | None
    row: int
    col: int


@dataclass(frozen=True)
class RangeRef:
    sheet: str | None
    row1: int
    col1: int
    row2: int
    col2: int


@dataclass(frozen=True)
class Unary:
    op: str
    operand: Node


@dataclass(frozen=True)
class Percent:
    operand: Node


@dataclass(frozen=True)
class Binary:
    op: str
    left: Node
    right: Node


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Node, ...] = field(default=())


Node = Union[Num, Str, Bool, Err, Empty, Ref, RangeRef, Unary, Percent, Binary, Call]  # noqa: UP007

#: Binary operators and their precedence (higher binds tighter; spec §2).
BINARY = {
    "=": 1,
    "<>": 1,
    "<": 1,
    ">": 1,
    "<=": 1,
    ">=": 1,
    "&": 2,
    "+": 3,
    "-": 3,
    "*": 4,
    "/": 4,
    "^": 5,
}

_CELL = r"\$?([A-Za-z]{1,3})\$?([0-9]+)"
_SHEET = r"(?:([A-Za-z_][A-Za-z0-9_.]*)|'((?:[^']|'')+)')!"
RE_REF = re.compile(rf"(?:{_SHEET})?{_CELL}(?::{_CELL})?(?![A-Za-z0-9_.(!])")
RE_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
RE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
OPERATORS = ("<=", ">=", "<>", "+", "-", "*", "/", "^", "&", "=", "<", ">", "%", "(", ")", ",")


@dataclass(frozen=True)
class Token:
    kind: str  # num, str, err, ref, func, bool, op, end
    text: str
    node: Node | None = None


def _col(letters: str) -> int:
    number = 0
    for letter in letters.upper():
        number = number * 26 + (ord(letter) - 64)
    return number


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch in " \t\r\n":
            i += 1
            continue
        if ch == '"':
            j, text = i + 1, []
            while True:
                if j >= n:
                    raise ParseError("unterminated text")
                if source[j] == '"':
                    if j + 1 < n and source[j + 1] == '"':
                        text.append('"')
                        j += 2
                        continue
                    break
                text.append(source[j])
                j += 1
            tokens.append(Token("str", "".join(text), Str("".join(text))))
            i = j + 1
            continue
        if ch == "#":
            for code in ERROR_LITERALS:
                if source[i : i + len(code)].upper() == code:
                    tokens.append(Token("err", code, Err(code)))
                    i += len(code)
                    break
            else:
                raise ParseError("unknown error literal")
            continue
        match = RE_REF.match(source, i)
        if match:
            plain, quoted, c1, r1, c2, r2 = match.groups()
            sheet = plain if plain is not None else (quoted.replace("''", "'") if quoted else None)
            if c2 is None:
                node: Node = Ref(sheet, int(r1), _col(c1))
            else:
                a, b = (int(r1), _col(c1)), (int(r2), _col(c2))
                node = RangeRef(
                    sheet, min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])
                )
            tokens.append(Token("ref", match.group(0), node))
            i = match.end()
            continue
        if ch.isascii() and (ch.isdigit() or ch == "."):
            match = RE_NUMBER.match(source, i)
            if not match:
                raise ParseError("bad number")
            tokens.append(Token("num", match.group(0), Num(float(match.group(0)))))
            i = match.end()
            continue
        match = RE_NAME.match(source, i)
        if match:
            name = match.group(0)
            j = match.end()
            while j < n and source[j] in " \t":
                j += 1
            if j < n and source[j] == "(":
                tokens.append(Token("func", name.upper()))
                i = match.end()
                continue
            if name.upper() in ("TRUE", "FALSE"):
                tokens.append(Token("bool", name.upper(), Bool(name.upper() == "TRUE")))
                i = match.end()
                continue
            raise ParseError(f"unknown name {name}")
        for op in OPERATORS:
            if source.startswith(op, i):
                tokens.append(Token("op", op))
                i += len(op)
                break
        else:
            raise ParseError(f"unexpected character {ch!r}")
    tokens.append(Token("end", ""))
    return tokens


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens, self.at = tokens, 0

    def peek(self) -> Token:
        return self.tokens[self.at]

    def take(self) -> Token:
        token = self.tokens[self.at]
        self.at += 1
        return token

    def expect(self, text: str) -> None:
        token = self.take()
        if token.kind != "op" or token.text != text:
            raise ParseError(f"expected {text}")

    def expression(self, min_prec: int = 1) -> Node:
        left = self.prefix()
        while True:
            token = self.peek()
            prec = BINARY.get(token.text) if token.kind == "op" else None
            if prec is None or prec < min_prec:
                return left
            self.take()
            right = self.expression(prec + 1)
            left = Binary(token.text, left, right)

    def prefix(self) -> Node:
        token = self.peek()
        if token.kind == "op" and token.text in ("+", "-"):
            self.take()
            return Unary(token.text, self.prefix())
        node = self.primary()
        while self.peek().kind == "op" and self.peek().text == "%":
            self.take()
            node = Percent(node)
        return node

    def primary(self) -> Node:
        token = self.take()
        if token.kind in ("num", "str", "err", "ref", "bool") and token.node is not None:
            return token.node
        if token.kind == "func":
            self.expect("(")
            args: list[Node] = []
            if self.peek().kind == "op" and self.peek().text == ")":
                self.take()
                return Call(token.text, ())
            while True:
                nxt = self.peek()
                if nxt.kind == "op" and nxt.text in (",", ")"):
                    args.append(Empty())
                else:
                    args.append(self.expression())
                sep = self.take()
                if sep.kind == "op" and sep.text == ",":
                    continue
                if sep.kind == "op" and sep.text == ")":
                    return Call(token.text, tuple(args))
                raise ParseError("expected , or )")
        if token.kind == "op" and token.text == "(":
            node = self.expression()
            self.expect(")")
            return node
        raise ParseError(f"unexpected {token.text or 'end'}")


def parse(formula: str) -> Node:
    """The AST of ``formula`` (``=…``); ``ParseError`` when it can't be read."""
    if not formula.startswith("="):
        raise ParseError("a formula starts with =")
    parser = _Parser(tokenize(formula[1:]))
    node = parser.expression()
    if parser.peek().kind != "end":
        raise ParseError("unexpected text after the formula")
    return node


def references(node: Node) -> list[Ref | RangeRef]:
    """Every cell and range reference in ``node`` (static, for the dependency graph)."""
    found: list[Ref | RangeRef] = []
    stack: list[Node] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Ref | RangeRef):
            found.append(current)
        elif isinstance(current, Unary | Percent):
            stack.append(current.operand)
        elif isinstance(current, Binary):
            stack.extend((current.left, current.right))
        elif isinstance(current, Call):
            stack.extend(current.args)
    return found

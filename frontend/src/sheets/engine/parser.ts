/**
 * Tokenizer and Pratt parser (spec §2) → an AST. Mirror of backend/numo9/sheets/formula/parser.py.
 */
import { ERROR_LITERALS } from "./values";

export class ParseError extends Error {}

export type Node =
  | { kind: "num"; value: number }
  | { kind: "str"; value: string }
  | { kind: "bool"; value: boolean }
  | { kind: "err"; code: string }
  | { kind: "empty" }
  | { kind: "ref"; sheet: string | null; row: number; col: number }
  | {
      kind: "range";
      sheet: string | null;
      row1: number;
      col1: number;
      row2: number;
      col2: number;
    }
  | { kind: "unary"; op: string; operand: Node }
  | { kind: "percent"; operand: Node }
  | { kind: "binary"; op: string; left: Node; right: Node }
  | { kind: "call"; name: string; args: Node[] };

export type RefNode = Extract<Node, { kind: "ref" | "range" }>;

/** Binary operators and their precedence (higher binds tighter; spec §2). */
export const BINARY: Record<string, number> = {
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
};

const CELL = String.raw`\$?([A-Za-z]{1,3})\$?([0-9]+)`;
const SHEET = String.raw`(?:([A-Za-z_][A-Za-z0-9_.]*)|'((?:[^']|'')+)')!`;
const RE_REF = new RegExp(`(?:${SHEET})?${CELL}(?::${CELL})?(?![A-Za-z0-9_.(!])`, "y");
const RE_NUMBER = /(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?/y;
const RE_NAME = /[A-Za-z_][A-Za-z0-9_.]*/y;
const OPERATORS = [
  "<=",
  ">=",
  "<>",
  "+",
  "-",
  "*",
  "/",
  "^",
  "&",
  "=",
  "<",
  ">",
  "%",
  "(",
  ")",
  ",",
];

interface Token {
  kind: "num" | "str" | "err" | "ref" | "func" | "bool" | "op" | "end";
  text: string;
  node?: Node;
  /** Offset of the token in the formula body (after `=`) — the formula bar's hints use it. */
  at: number;
}

export function columnNumber(letters: string): number {
  let number = 0;
  for (const letter of letters.toUpperCase()) number = number * 26 + (letter.charCodeAt(0) - 64);
  return number;
}

function match(re: RegExp, source: string, at: number): RegExpExecArray | null {
  re.lastIndex = at;
  return re.exec(source);
}

export function tokenize(source: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  const n = source.length;
  while (i < n) {
    const ch = source[i]!;
    if (" \t\r\n".includes(ch)) {
      i += 1;
      continue;
    }
    if (ch === '"') {
      let j = i + 1;
      let text = "";
      for (;;) {
        if (j >= n) throw new ParseError("unterminated text");
        if (source[j] === '"') {
          if (source[j + 1] === '"') {
            text += '"';
            j += 2;
            continue;
          }
          break;
        }
        text += source[j];
        j += 1;
      }
      tokens.push({ kind: "str", text, node: { kind: "str", value: text }, at: i });
      i = j + 1;
      continue;
    }
    if (ch === "#") {
      const code = ERROR_LITERALS.find(
        (literal) => source.slice(i, i + literal.length).toUpperCase() === literal,
      );
      if (!code) throw new ParseError("unknown error literal");
      tokens.push({ kind: "err", text: code, node: { kind: "err", code }, at: i });
      i += code.length;
      continue;
    }
    const ref = match(RE_REF, source, i);
    if (ref) {
      const [text, plain, quoted, c1, r1, c2, r2] = ref;
      const sheet = plain ?? (quoted !== undefined ? quoted.replace(/''/g, "'") : null);
      let node: Node;
      if (c2 === undefined) {
        node = { kind: "ref", sheet, row: Number(r1), col: columnNumber(c1!) };
      } else {
        const a = [Number(r1), columnNumber(c1!)] as const;
        const b = [Number(r2), columnNumber(c2)] as const;
        node = {
          kind: "range",
          sheet,
          row1: Math.min(a[0], b[0]),
          col1: Math.min(a[1], b[1]),
          row2: Math.max(a[0], b[0]),
          col2: Math.max(a[1], b[1]),
        };
      }
      tokens.push({ kind: "ref", text, node, at: i });
      i += text.length;
      continue;
    }
    if ((ch >= "0" && ch <= "9") || ch === ".") {
      const number = match(RE_NUMBER, source, i);
      if (!number) throw new ParseError("bad number");
      tokens.push({
        kind: "num",
        text: number[0],
        node: { kind: "num", value: Number(number[0]) },
        at: i,
      });
      i += number[0].length;
      continue;
    }
    const name = match(RE_NAME, source, i);
    if (name) {
      const word = name[0];
      let j = i + word.length;
      while (j < n && (source[j] === " " || source[j] === "\t")) j += 1;
      if (source[j] === "(") {
        tokens.push({ kind: "func", text: word.toUpperCase(), at: i });
        i += word.length;
        continue;
      }
      const upper = word.toUpperCase();
      if (upper === "TRUE" || upper === "FALSE") {
        tokens.push({
          kind: "bool",
          text: upper,
          node: { kind: "bool", value: upper === "TRUE" },
          at: i,
        });
        i += word.length;
        continue;
      }
      throw new ParseError(`unknown name ${word}`);
    }
    const op = OPERATORS.find((candidate) => source.startsWith(candidate, i));
    if (!op) throw new ParseError(`unexpected character ${ch}`);
    tokens.push({ kind: "op", text: op, at: i });
    i += op.length;
  }
  tokens.push({ kind: "end", text: "", at: n });
  return tokens;
}

class Parser {
  private at = 0;
  constructor(private readonly tokens: Token[]) {}

  peek(): Token {
    return this.tokens[this.at]!;
  }

  take(): Token {
    return this.tokens[this.at++]!;
  }

  private isOp(token: Token, text: string): boolean {
    return token.kind === "op" && token.text === text;
  }

  expect(text: string): void {
    if (!this.isOp(this.take(), text)) throw new ParseError(`expected ${text}`);
  }

  expression(minPrec = 1): Node {
    let left = this.prefix();
    for (;;) {
      const token = this.peek();
      const prec = token.kind === "op" ? BINARY[token.text] : undefined;
      if (prec === undefined || prec < minPrec) return left;
      this.take();
      const right = this.expression(prec + 1);
      left = { kind: "binary", op: token.text, left, right };
    }
  }

  prefix(): Node {
    const token = this.peek();
    if (token.kind === "op" && (token.text === "+" || token.text === "-")) {
      this.take();
      return { kind: "unary", op: token.text, operand: this.prefix() };
    }
    let node = this.primary();
    while (this.isOp(this.peek(), "%")) {
      this.take();
      node = { kind: "percent", operand: node };
    }
    return node;
  }

  primary(): Node {
    const token = this.take();
    if (token.node && ["num", "str", "err", "ref", "bool"].includes(token.kind)) return token.node;
    if (token.kind === "func") {
      this.expect("(");
      const args: Node[] = [];
      if (this.isOp(this.peek(), ")")) {
        this.take();
        return { kind: "call", name: token.text, args };
      }
      for (;;) {
        const next = this.peek();
        if (this.isOp(next, ",") || this.isOp(next, ")")) args.push({ kind: "empty" });
        else args.push(this.expression());
        const sep = this.take();
        if (this.isOp(sep, ",")) continue;
        if (this.isOp(sep, ")")) return { kind: "call", name: token.text, args };
        throw new ParseError("expected , or )");
      }
    }
    if (this.isOp(token, "(")) {
      const node = this.expression();
      this.expect(")");
      return node;
    }
    throw new ParseError(`unexpected ${token.text || "end"}`);
  }
}

/** The AST of `formula` (`=…`); throws `ParseError` when it can't be read. */
export function parse(formula: string): Node {
  if (!formula.startsWith("=")) throw new ParseError("a formula starts with =");
  const parser = new Parser(tokenize(formula.slice(1)));
  const node = parser.expression();
  if (parser.peek().kind !== "end") throw new ParseError("unexpected text after the formula");
  return node;
}

/** Every cell and range reference in `node` (static, for the dependency graph). */
export function references(node: Node): RefNode[] {
  const found: RefNode[] = [];
  const stack: Node[] = [node];
  while (stack.length) {
    const current = stack.pop()!;
    switch (current.kind) {
      case "ref":
      case "range":
        found.push(current);
        break;
      case "unary":
      case "percent":
        stack.push(current.operand);
        break;
      case "binary":
        stack.push(current.left, current.right);
        break;
      case "call":
        stack.push(...current.args);
        break;
      default:
        break;
    }
  }
  return found;
}

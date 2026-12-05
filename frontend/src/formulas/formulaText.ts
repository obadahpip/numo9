/**
 * Formula text helpers for the Formula Registry admin (H-11-T06): syntax highlighting tokens
 * (numbers, inputs, functions, operators; names that aren't declared inputs flagged) and the
 * version diff (token-level expression diff, input and unit changes). Pure functions.
 */
import type { Formula, FormulaInput } from "./formulasApi";

/** The functions of the safe evaluator (ADR-0014 §1). */
export const FUNCTIONS = [
  "sqrt",
  "ln",
  "exp",
  "min",
  "max",
  "abs",
  "round",
  "ceil",
  "floor",
  "norm_ppf",
] as const;

export type TokenKind =
  | "number"
  | "input"
  | "unknown"
  | "function"
  | "operator"
  | "paren"
  | "comma"
  | "space"
  | "invalid";

export interface Token {
  kind: TokenKind;
  text: string;
}

const PATTERN =
  /(\s+)|(\d[\d_]*(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|([A-Za-z_][A-Za-z0-9_]*)|(\*\*|[+\-*/])|([()])|(,)|(.)/gy;

/** Tokens of `expression`; a name is an input when declared, a function when called. */
export function tokenize(expression: string, inputs: readonly string[] = []): Token[] {
  const tokens: Token[] = [];
  const declared = new Set(inputs);
  PATTERN.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = PATTERN.exec(expression)) !== null) {
    const [text, space, number, name, operator, paren, comma] = match;
    if (space) tokens.push({ kind: "space", text });
    else if (number) tokens.push({ kind: "number", text });
    else if (name) {
      const called = /^\s*\(/.test(expression.slice(PATTERN.lastIndex));
      if (called && (FUNCTIONS as readonly string[]).includes(name))
        tokens.push({ kind: "function", text });
      else tokens.push({ kind: declared.has(name) ? "input" : "unknown", text });
    } else if (operator) tokens.push({ kind: "operator", text });
    else if (paren) tokens.push({ kind: "paren", text });
    else if (comma) tokens.push({ kind: "comma", text });
    else tokens.push({ kind: "invalid", text });
  }
  return tokens;
}

/** Names used in the expression that aren't declared inputs (shown before saving). */
export function unknownNames(expression: string, inputs: readonly string[]): string[] {
  return [
    ...new Set(
      tokenize(expression, inputs)
        .filter((t) => t.kind === "unknown")
        .map((t) => t.text),
    ),
  ];
}

export interface Segment {
  op: "same" | "add" | "del";
  text: string;
}

/** Token-level diff of two expressions (longest common subsequence). */
export function diffExpression(before: string, after: string): Segment[] {
  const a = tokenize(before)
    .filter((t) => t.kind !== "space")
    .map((t) => t.text);
  const b = tokenize(after)
    .filter((t) => t.kind !== "space")
    .map((t) => t.text);
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () =>
    Array<number>(b.length + 1).fill(0),
  );
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lcs[i]![j] =
        a[i] === b[j] ? lcs[i + 1]![j + 1]! + 1 : Math.max(lcs[i + 1]![j]!, lcs[i]![j + 1]!);
  const out: Segment[] = [];
  const push = (op: Segment["op"], text: string) => {
    const last = out[out.length - 1];
    if (last && last.op === op) last.text += ` ${text}`;
    else out.push({ op, text });
  };
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      push("same", a[i]!);
      i++;
      j++;
    } else if (lcs[i + 1]![j]! >= lcs[i]![j + 1]!) push("del", a[i++]!);
    else push("add", b[j++]!);
  }
  while (i < a.length) push("del", a[i++]!);
  while (j < b.length) push("add", b[j++]!);
  return out;
}

export interface InputChange {
  name: string;
  change: "added" | "removed" | "changed";
  fields: (keyof FormulaInput)[];
}

const COMPARED: (keyof FormulaInput)[] = ["label", "unit", "min", "max", "exclusive_min", "sample"];

/** Inputs added, removed or changed between two versions. */
export function diffInputs(before: FormulaInput[], after: FormulaInput[]): InputChange[] {
  const old = new Map(before.map((row) => [row.name, row]));
  const changes: InputChange[] = [];
  for (const row of after) {
    const was = old.get(row.name);
    if (!was) changes.push({ name: row.name, change: "added", fields: [] });
    else {
      const fields = COMPARED.filter((f) => (was[f] ?? null) !== (row[f] ?? null));
      if (fields.length) changes.push({ name: row.name, change: "changed", fields });
      old.delete(row.name);
    }
  }
  for (const name of old.keys()) changes.push({ name, change: "removed", fields: [] });
  return changes;
}

/** Which top-level fields differ between two versions. */
export function changedFields(before: Formula, after: Formula): string[] {
  return (["expression", "output_unit", "effective_from", "name", "source_note"] as const).filter(
    (f) => before[f] !== after[f],
  );
}

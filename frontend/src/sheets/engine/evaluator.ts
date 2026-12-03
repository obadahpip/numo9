/**
 * Evaluates an AST against cell values (spec §3, §5). Mirror of
 * backend/numo9/sheets/formula/evaluator.py.
 */
import { MAX_COLS, MAX_ROWS } from "./cells";
import type { Node } from "./parser";
import {
  BLANK,
  DIV0,
  ErrorValue,
  NAME,
  NUM,
  REF,
  RangeValue,
  VALUE,
  compare,
  finite,
  round15,
  toNumber,
  toText,
  type Scalar,
  type Value,
} from "./values";

/** (canonical tab name, row, col) → the cell's value. */
export type CellReader = (sheet: string, row: number, col: number) => Scalar;

export interface Context {
  sheet: string;
  /** lower-case → canonical tab name. */
  sheetNames: Map<string, string>;
  read: CellReader;
}

function resolve(ctx: Context, name: string | null): string | undefined {
  return name === null ? ctx.sheet : ctx.sheetNames.get(name.toLowerCase());
}

/** A function argument: its node and its (lazily computed) value. */
export class Arg {
  private done = false;
  private cached: Value = BLANK;
  constructor(
    readonly node: Node,
    private readonly ctx: Context,
  ) {}
  get isReference(): boolean {
    return this.node.kind === "ref" || this.node.kind === "range";
  }
  get isEmpty(): boolean {
    return this.node.kind === "empty";
  }
  value(): Value {
    if (!this.done) {
      this.cached = evaluate(this.node, this.ctx);
      this.done = true;
    }
    return this.cached;
  }
  scalar(): Scalar {
    return scalar(this.value());
  }
}

/** A range where one value is needed: one cell → its value, more → `#VALUE!` (spec §3). */
export function scalar(value: Value): Scalar {
  if (value instanceof RangeValue) {
    if (value.height === 1 && value.width === 1) return value.rows[0]![0]!;
    return new ErrorValue(VALUE);
  }
  return value;
}

function arith(op: string, a: number, b: number): Scalar {
  let result: number;
  switch (op) {
    case "+":
      result = a + b;
      break;
    case "-":
      result = a - b;
      break;
    case "*":
      result = a * b;
      break;
    case "/":
      if (b === 0) return new ErrorValue(DIV0);
      result = a / b;
      break;
    default:
      if (a === 0 && b === 0) return new ErrorValue(NUM);
      if (a === 0 && b < 0) return new ErrorValue(DIV0);
      if (a < 0 && !Number.isInteger(b)) return new ErrorValue(NUM);
      result = Math.pow(a, b);
      if (Number.isNaN(result)) return new ErrorValue(NUM);
  }
  return finite(result);
}

type CallFunction = (name: string, args: Arg[]) => Value;
let callFunction: CallFunction = () => new ErrorValue(NAME);

/** functions.ts plugs the registry in (keeps the module graph acyclic). */
export function installFunctions(call: CallFunction): void {
  callFunction = call;
}

export function evaluate(node: Node, ctx: Context): Value {
  switch (node.kind) {
    case "num":
      return finite(node.value);
    case "str":
      return node.value;
    case "bool":
      return node.value;
    case "err":
      return new ErrorValue(node.code);
    case "empty":
      return BLANK;
    case "ref": {
      const sheet = resolve(ctx, node.sheet);
      if (!sheet || node.row < 1 || node.row > MAX_ROWS || node.col < 1 || node.col > MAX_COLS) {
        return new ErrorValue(REF);
      }
      return ctx.read(sheet, node.row, node.col);
    }
    case "range": {
      const sheet = resolve(ctx, node.sheet);
      if (
        !sheet ||
        node.row1 < 1 ||
        node.row2 > MAX_ROWS ||
        node.col1 < 1 ||
        node.col2 > MAX_COLS
      ) {
        return new ErrorValue(REF);
      }
      const rows: Scalar[][] = [];
      for (let row = node.row1; row <= node.row2; row += 1) {
        const line: Scalar[] = [];
        for (let col = node.col1; col <= node.col2; col += 1) line.push(ctx.read(sheet, row, col));
        rows.push(line);
      }
      return new RangeValue(rows);
    }
    case "unary": {
      const value = toNumber(scalar(evaluate(node.operand, ctx)));
      if (value instanceof ErrorValue) return value;
      return node.op === "-" ? -value : value;
    }
    case "percent": {
      const value = toNumber(scalar(evaluate(node.operand, ctx)));
      if (value instanceof ErrorValue) return value;
      return value / 100;
    }
    case "binary": {
      const left = scalar(evaluate(node.left, ctx));
      const right = scalar(evaluate(node.right, ctx));
      const op = node.op;
      if (op === "&") {
        const a = toText(left);
        const b = toText(right);
        if (a instanceof ErrorValue) return a;
        if (b instanceof ErrorValue) return b;
        return a + b;
      }
      if (op === "=" || op === "<>" || op === "<" || op === ">" || op === "<=" || op === ">=") {
        if (left instanceof ErrorValue) return left;
        if (right instanceof ErrorValue) return right;
        const order = compare(left, right);
        if (op === "=") return order === 0;
        if (op === "<>") return order !== 0;
        if (op === "<") return order < 0;
        if (op === ">") return order > 0;
        if (op === "<=") return order <= 0;
        return order >= 0;
      }
      const a = toNumber(left);
      const b = toNumber(right);
      if (a instanceof ErrorValue) return a;
      if (b instanceof ErrorValue) return b;
      return arith(op, a, b);
    }
    case "call":
      return callFunction(
        node.name,
        node.args.map((arg) => new Arg(arg, ctx)),
      );
  }
}

/**
 * A formula's final value (spec §5): blank → 0, a one-cell range → its value, a number in its
 * 15-digit form.
 */
export function finalValue(value: Value): Scalar {
  const single = scalar(value);
  if (single === BLANK) return 0;
  if (typeof single === "number") return round15(single);
  return single;
}

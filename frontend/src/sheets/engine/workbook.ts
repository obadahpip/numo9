/**
 * Workbook recalculation (spec §5, §6): the static dependency graph of the formula cells, cells on
 * a cycle, evaluation in topological order. Mirror of backend/numo9/sheets/formula/workbook.py.
 */
import { address, parseAddress, type Cells, type StoredCell } from "./cells";
import { evaluate, finalValue, type Context } from "./evaluator";
import { ServerOnly } from "./functions";
import { ParseError, parse, references, type Node } from "./parser";
import { BLANK, CIRC, ERROR, ErrorValue, fromJson, type Scalar } from "./values";

/** `"Tab!A1"`-style key of a cell: tab name and address joined by `!`. */
export type Key = string;
export const keyOf = (sheet: string, where: string): Key => `${sheet}!${where}`;
export function splitKey(key: Key): [string, string] {
  const at = key.lastIndexOf("!");
  return [key.slice(0, at), key.slice(at + 1)];
}

function literal(cell: StoredCell): Scalar {
  if (typeof cell === "object" && cell !== null) {
    return "v" in cell && cell.v !== undefined && !("f" in cell) ? fromJson(cell.v) : BLANK;
  }
  return fromJson(cell);
}

const PARSED = new Map<string, Node | ParseError>();

/** The AST of a formula text (cached: stored references are absolute). */
export function parsed(formula: string): Node | ParseError {
  let node = PARSED.get(formula);
  if (node === undefined) {
    try {
      node = parse(formula);
    } catch (error) {
      if (!(error instanceof ParseError)) throw error;
      node = error;
    }
    if (PARSED.size > 50_000) PARSED.clear();
    PARSED.set(formula, node);
  }
  return node;
}

/** The formula cells of one tab, findable by row for range lookups. */
class Formulas {
  readonly byRow = new Map<number, [number, Key][]>();
  rows: number[] = [];
  private sorted = true;

  add(row: number, col: number, key: Key): void {
    let line = this.byRow.get(row);
    if (!line) {
      line = [];
      this.byRow.set(row, line);
      this.rows.push(row);
      this.sorted = false;
    }
    line.push([col, key]);
  }

  within(row1: number, col1: number, row2: number, col2: number): Key[] {
    if (!this.sorted) {
      this.rows.sort((a, b) => a - b);
      this.sorted = true;
    }
    const found: Key[] = [];
    let lo = 0;
    let hi = this.rows.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (this.rows[mid]! < row1) lo = mid + 1;
      else hi = mid;
    }
    for (let i = lo; i < this.rows.length && this.rows[i]! <= row2; i += 1) {
      for (const [col, key] of this.byRow.get(this.rows[i]!)!) {
        if (col >= col1 && col <= col2) found.push(key);
      }
    }
    return found;
  }
}

export type Sheets = Record<string, Cells>;

/** One recalculation of a workbook: `sheets` maps tab names (in tab order) to their cells. */
export class Recalculation {
  readonly order = new Map<string, number>();
  readonly names = new Map<string, string>();
  readonly values = new Map<Key, Scalar>();
  readonly nodes = new Map<Key, Node | ParseError>();
  readonly position = new Map<Key, [string, number, number]>();
  readonly deps = new Map<Key, Key[]>();
  private readonly index = new Map<string, Formulas>();

  constructor(readonly sheets: Sheets) {
    Object.keys(sheets).forEach((name, i) => {
      this.order.set(name, i);
      this.names.set(name.toLowerCase(), name);
      this.index.set(name, new Formulas());
    });
    for (const [name, cells] of Object.entries(sheets)) {
      for (const [where, cell] of Object.entries(cells)) {
        if (typeof cell === "object" && cell !== null && typeof cell.f === "string") {
          const spot = parseAddress(where);
          if (!spot) continue;
          const key = keyOf(name, where);
          this.nodes.set(key, parsed(cell.f));
          this.position.set(key, [name, spot[0], spot[1]]);
          this.index.get(name)!.add(spot[0], spot[1], key);
        }
      }
    }
    for (const key of this.nodes.keys()) this.deps.set(key, this.dependencies(key));
  }

  private dependencies(key: Key): Key[] {
    const node = this.nodes.get(key)!;
    if (node instanceof ParseError) return [];
    const own = this.position.get(key)![0];
    const found = new Set<Key>();
    for (const ref of references(node)) {
      const sheet = ref.sheet === null ? own : this.names.get(ref.sheet.toLowerCase());
      if (sheet === undefined) continue;
      const rect =
        ref.kind === "ref"
          ? ([ref.row, ref.col, ref.row, ref.col] as const)
          : ([ref.row1, ref.col1, ref.row2, ref.col2] as const);
      for (const target of this.index.get(sheet)!.within(...rect)) found.add(target);
    }
    return [...found];
  }

  sortKey(key: Key): [number, number, number] {
    const [sheet, row, col] = this.position.get(key)!;
    return [this.order.get(sheet)!, row, col];
  }

  compareKeys = (a: Key, b: Key): number => {
    const x = this.sortKey(a);
    const y = this.sortKey(b);
    return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
  };

  read = (sheet: string, row: number, col: number): Scalar => {
    const where = address(row, col);
    const key = keyOf(sheet, where);
    const computed = this.values.get(key);
    if (computed !== undefined) return computed;
    const cell = this.sheets[sheet]?.[where];
    return cell === undefined ? BLANK : literal(cell);
  };

  evaluateCell(key: Key): Scalar {
    const node = this.nodes.get(key)!;
    if (node instanceof ParseError) return new ErrorValue(ERROR);
    const [sheet] = this.position.get(key)!;
    const ctx: Context = { sheet, sheetNames: this.names, read: this.read };
    try {
      return finalValue(evaluate(node, ctx));
    } catch (error) {
      if (!(error instanceof ServerOnly)) throw error;
      // L-02 ledger functions: the server's cached value stands.
      const [tab, where] = splitKey(key);
      const cell = this.sheets[tab]?.[where];
      return typeof cell === "object" && cell !== null ? fromJson(cell.v) : BLANK;
    }
  }

  /** The cells left on cycles (L-01-T05 names their paths). */
  cycles(): Map<Key, ErrorValue> {
    return new Map();
  }

  run(): Map<Key, Scalar> {
    for (const [key, error] of this.cycles()) this.values.set(key, error);
    const pending = new Map<Key, number>();
    for (const key of this.nodes.keys()) if (!this.values.has(key)) pending.set(key, 0);
    const users = new Map<Key, Key[]>();
    for (const key of pending.keys()) {
      for (const dep of this.deps.get(key)!) {
        if (pending.has(dep)) {
          pending.set(key, pending.get(key)! + 1);
          const list = users.get(dep);
          if (list) list.push(key);
          else users.set(dep, [key]);
        }
      }
    }
    const ready = [...pending.entries()]
      .filter(([, n]) => n === 0)
      .map(([key]) => key)
      .sort(this.compareKeys);
    for (let at = 0; at < ready.length; at += 1) {
      const key = ready[at]!;
      this.values.set(key, this.evaluateCell(key));
      for (const user of users.get(key) ?? []) {
        const left = pending.get(user)! - 1;
        pending.set(user, left);
        if (left === 0) ready.push(user);
      }
    }
    for (const key of pending.keys()) {
      if (!this.values.has(key)) this.values.set(key, new ErrorValue(CIRC));
    }
    const result = new Map<Key, Scalar>();
    for (const key of this.nodes.keys()) result.set(key, this.values.get(key)!);
    return result;
  }
}

/** Every formula cell's final value, keyed `Tab!A1`. */
export function recalculate(sheets: Sheets): Map<Key, Scalar> {
  return new Recalculation(sheets).run();
}

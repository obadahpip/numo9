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
/** A #CIRC path lists at most this many steps before "…" (spec §6). */
export const PATH_STEPS = 10;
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
    if (computed !== undefined) {
      // A cell using a cycle: #CIRC without the path.
      if (computed instanceof ErrorValue && computed.path) return new ErrorValue(computed.code);
      return computed;
    }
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

  /** Strongly connected components of the formula graph (Tarjan, iterative). */
  private components(): Key[][] {
    const index = new Map<Key, number>();
    const low = new Map<Key, number>();
    const stack: Key[] = [];
    const onStack = new Set<Key>();
    const found: Key[][] = [];
    let counter = 0;
    for (const root of this.nodes.keys()) {
      if (index.has(root)) continue;
      const work: [Key, number][] = [[root, 0]];
      index.set(root, counter);
      low.set(root, counter);
      counter += 1;
      stack.push(root);
      onStack.add(root);
      while (work.length) {
        const top = work[work.length - 1]!;
        const [key, at] = top;
        const deps = this.deps.get(key)!;
        if (at < deps.length) {
          top[1] = at + 1;
          const next = deps[at]!;
          if (!index.has(next)) {
            index.set(next, counter);
            low.set(next, counter);
            counter += 1;
            stack.push(next);
            onStack.add(next);
            work.push([next, 0]);
          } else if (onStack.has(next)) {
            low.set(key, Math.min(low.get(key)!, index.get(next)!));
          }
          continue;
        }
        work.pop();
        if (work.length) {
          const parent = work[work.length - 1]![0];
          low.set(parent, Math.min(low.get(parent)!, low.get(key)!));
        }
        if (low.get(key) === index.get(key)) {
          const component: Key[] = [];
          for (;;) {
            const member = stack.pop()!;
            onStack.delete(member);
            component.push(member);
            if (member === key) break;
          }
          found.push(component);
        }
      }
    }
    return found;
  }

  private memberDeps = new Map<Key, Key[]>();

  private sortedDeps(key: Key, members: Set<Key>): Key[] {
    let cached = this.memberDeps.get(key);
    if (!cached) {
      cached = this.deps
        .get(key)!
        .filter((d) => members.has(d))
        .sort(this.compareKeys);
      this.memberDeps.set(key, cached);
    }
    return cached;
  }

  /**
   * The shortest cycle from `start` back to it (neighbours in tab, row, column order).
   * Breadth-first up to `PATH_STEPS` steps: a longer cycle is its first `PATH_STEPS` steps, `null`
   * (shown "…") and `start` — so a 10,000-cell ring stays linear.
   */
  private path(start: Key, members: Set<Key>): (Key | null)[] {
    const parents = new Map<Key, Key>();
    const depth = new Map<Key, number>([[start, 0]]);
    const queue: Key[] = [start];
    let far: Key | null = null;
    const chain = (end: Key): Key[] => {
      const found = [end];
      while (found[found.length - 1] !== start) found.push(parents.get(found[found.length - 1]!)!);
      return found.reverse();
    };
    for (let at = 0; at < queue.length; at += 1) {
      const current = queue[at]!;
      if (depth.get(current)! >= PATH_STEPS) {
        far = far ?? current;
        continue;
      }
      for (const next of this.sortedDeps(current, members)) {
        if (next === start) return [...chain(current), start];
        if (!depth.has(next)) {
          depth.set(next, depth.get(current)! + 1);
          parents.set(next, current);
          queue.push(next);
        }
      }
    }
    return far !== null ? [...chain(far), null, start] : [start, start];
  }

  label(key: Key | null, sheet: string): string {
    if (key === null) return "…";
    const [tab, where] = splitKey(key);
    return tab === sheet ? where : `${tab}!${where}`;
  }

  /** Every cell on a cycle → `#CIRC` with its cell path (spec §6). */
  cycles(): Map<Key, ErrorValue> {
    const found = new Map<Key, ErrorValue>();
    this.memberDeps = new Map();
    for (const component of this.components()) {
      const only = component[0]!;
      if (component.length === 1 && !this.deps.get(only)!.includes(only)) continue;
      const members = new Set(component);
      for (const key of component) {
        const [sheet] = splitKey(key);
        const path = this.path(key, members).map((k) => this.label(k, sheet));
        found.set(key, new ErrorValue(CIRC, path));
      }
    }
    return found;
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

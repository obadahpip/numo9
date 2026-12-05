/**
 * The function registry (spec §7). Mirror of backend/numo9/sheets/formula/functions.py. L-02 adds
 * the ledger functions as `server: true` — the browser never evaluates them.
 */
import { Arg, installFunctions } from "./evaluator";
import {
  BLANK,
  DIV0,
  ERROR,
  ErrorValue,
  NA,
  NAME,
  REF,
  RangeValue,
  VALUE,
  compare,
  finite,
  roundHalfAway,
  textToNumber,
  toBool,
  toNumber,
  type Scalar,
  type Value,
} from "./values";

type Impl = (args: Arg[]) => Value;

export interface FunctionSpec {
  name: string;
  minArgs: number;
  maxArgs: number | null;
  impl: Impl;
  /** Evaluated by the server only (L-02 ledger functions); the browser shows the cached value. */
  server?: boolean;
}

export const FUNCTIONS = new Map<string, FunctionSpec>();

export function register(spec: FunctionSpec): void {
  FUNCTIONS.set(spec.name, spec);
}

/** Thrown when a server-only function is met: the caller keeps the cell's cached value. */
export class ServerOnly extends Error {}

function call(name: string, args: Arg[]): Value {
  const spec = FUNCTIONS.get(name);
  if (!spec) return new ErrorValue(NAME);
  if (spec.server) throw new ServerOnly(name);
  if (args.length < spec.minArgs || (spec.maxArgs !== null && args.length > spec.maxArgs)) {
    return new ErrorValue(ERROR);
  }
  return spec.impl(args);
}

installFunctions(call);

// ---- helpers ---------------------------------------------------------------------------------

const isRangeLike = (arg: Arg, value: Value) => arg.isReference || value instanceof RangeValue;

/** SUM-style numbers: references give their numbers (errors propagate), value arguments are
 * converted (spec §7, SUM). */
function numbers(args: Arg[]): number[] | ErrorValue {
  const found: number[] = [];
  for (const arg of args) {
    const value = arg.value();
    if (isRangeLike(arg, value)) {
      if (value instanceof ErrorValue) return value;
      const cells = value instanceof RangeValue ? value.cells() : [value];
      for (const cell of cells) {
        if (cell instanceof ErrorValue) return cell;
        if (typeof cell === "number") found.push(cell);
      }
    } else {
      const number = toNumber(value as Scalar);
      if (number instanceof ErrorValue) return number;
      found.push(number);
    }
  }
  return found;
}

function fsum(values: number[]): number | ErrorValue {
  let total = 0;
  for (const value of values) total = total + value;
  return finite(total);
}

function sum(args: Arg[]): Value {
  const found = numbers(args);
  return found instanceof ErrorValue ? found : fsum(found);
}

function average(args: Arg[]): Value {
  const found = numbers(args);
  if (found instanceof ErrorValue) return found;
  if (!found.length) return new ErrorValue(DIV0);
  const total = fsum(found);
  if (total instanceof ErrorValue) return total;
  return finite(total / found.length);
}

function minMax(pick: (values: number[]) => number): Impl {
  return (args) => {
    const found = numbers(args);
    if (found instanceof ErrorValue) return found;
    return found.length ? pick(found) : 0;
  };
}

function count(args: Arg[]): Value {
  let total = 0;
  for (const arg of args) {
    const value = arg.value();
    if (isRangeLike(arg, value)) {
      if (value instanceof RangeValue) {
        total += value.cells().filter((cell) => typeof cell === "number").length;
      } else if (typeof value === "number") total += 1;
    } else if (!(toNumber(value as Scalar) instanceof ErrorValue)) total += 1;
  }
  return total;
}

function counta(args: Arg[]): Value {
  let total = 0;
  for (const arg of args) {
    const value = arg.value();
    if (isRangeLike(arg, value)) {
      const cells = value instanceof RangeValue ? value.cells() : [value];
      total += cells.filter((cell) => cell !== BLANK).length;
    } else total += 1;
  }
  return total;
}

function abs(args: Arg[]): Value {
  const number = toNumber(args[0]!.scalar());
  return number instanceof ErrorValue ? number : Math.abs(number);
}

function round(args: Arg[]): Value {
  const number = toNumber(args[0]!.scalar());
  if (number instanceof ErrorValue) return number;
  const places = toNumber(args[1]!.scalar());
  if (places instanceof ErrorValue) return places;
  return roundHalfAway(number, Math.trunc(places));
}

function iff(args: Arg[]): Value {
  const test = toBool(args[0]!.scalar());
  if (test instanceof ErrorValue) return test;
  if (test) return args[1]!.value();
  return args.length > 2 ? args[2]!.value() : false;
}

function iferror(args: Arg[]): Value {
  const value = args[0]!.scalar();
  return value instanceof ErrorValue ? args[1]!.value() : value;
}

function logical(args: Arg[]): boolean[] | ErrorValue {
  const found: boolean[] = [];
  for (const arg of args) {
    const value = arg.value();
    if (isRangeLike(arg, value)) {
      if (value instanceof ErrorValue) return value;
      const cells = value instanceof RangeValue ? value.cells() : [value];
      for (const cell of cells) {
        if (cell instanceof ErrorValue) return cell;
        if (typeof cell === "boolean") found.push(cell);
        else if (typeof cell === "number") found.push(cell !== 0);
      }
    } else {
      const flag = toBool(value as Scalar);
      if (flag instanceof ErrorValue) return flag;
      found.push(flag);
    }
  }
  return found.length ? found : new ErrorValue(VALUE);
}

function and(args: Arg[]): Value {
  const flags = logical(args);
  return flags instanceof ErrorValue ? flags : flags.every(Boolean);
}

function or(args: Arg[]): Value {
  const flags = logical(args);
  return flags instanceof ErrorValue ? flags : flags.some(Boolean);
}

function not(args: Arg[]): Value {
  const flag = toBool(args[0]!.scalar());
  return flag instanceof ErrorValue ? flag : !flag;
}

// ---- SUMIF -----------------------------------------------------------------------------------

const CRITERION = /^(<=|>=|<>|<|>|=)?([\s\S]*)$/;

const sameType = (a: Scalar, b: Scalar) =>
  a !== BLANK && !(a instanceof ErrorValue) && typeof a === typeof b;

/** A cell matcher for SUMIF's criteria (spec §7). */
function criterion(raw: Scalar): ((cell: Scalar) => boolean) | ErrorValue {
  if (raw instanceof ErrorValue) return raw;
  const value = raw === BLANK ? "" : raw;
  if (typeof value !== "string") {
    return (cell) => sameType(cell, value) && compare(cell, value) === 0;
  }
  const match = CRITERION.exec(value)!;
  const op = match[1] ?? "=";
  const operand = match[2] ?? "";
  const number = operand.replace(/^ +| +$/g, "") ? textToNumber(operand) : new ErrorValue(VALUE);
  const target: Scalar = number instanceof ErrorValue ? operand : number;
  if (operand === "") {
    if (op === "=") return (cell) => cell === BLANK || cell === "";
    if (op === "<>") return (cell) => cell !== BLANK && cell !== "";
    return () => false;
  }
  return (cell) => {
    if (cell instanceof ErrorValue) return false;
    if (op === "=" || op === "<>") {
      const same = sameType(cell, target) && compare(cell, target) === 0;
      return op === "=" ? same : !same;
    }
    if (!sameType(cell, target)) return false;
    const order = compare(cell, target);
    if (op === "<") return order < 0;
    if (op === ">") return order > 0;
    if (op === "<=") return order <= 0;
    return order >= 0;
  };
}

const asRange = (value: Value) =>
  value instanceof RangeValue ? value : new RangeValue([[value as Scalar]]);

function sumif(args: Arg[]): Value {
  const raw = args[0]!.value();
  if (raw instanceof ErrorValue) return raw;
  const area = asRange(raw);
  const matcher = criterion(args[1]!.scalar());
  if (matcher instanceof ErrorValue) return matcher;
  let summed = area;
  if (args.length > 2) {
    const other = args[2]!.value();
    if (other instanceof ErrorValue) return other;
    summed = asRange(other);
    if (summed.height !== area.height || summed.width !== area.width) {
      return new ErrorValue(VALUE);
    }
  }
  const cells = area.cells();
  const adds = summed.cells();
  let total = 0;
  for (let i = 0; i < cells.length; i += 1) {
    if (matcher(cells[i]!)) {
      const add = adds[i]!;
      if (add instanceof ErrorValue) return add;
      if (typeof add === "number") total = total + add;
    }
  }
  return finite(total);
}

// ---- lookups ---------------------------------------------------------------------------------

function vlookup(args: Arg[]): Value {
  const wanted = args[0]!.scalar();
  if (wanted instanceof ErrorValue) return wanted;
  if (!args[1]!.isReference) return new ErrorValue(VALUE);
  const raw = args[1]!.value();
  if (raw instanceof ErrorValue) return raw;
  const table = asRange(raw);
  const col = toNumber(args[2]!.scalar());
  if (col instanceof ErrorValue) return col;
  const index = Math.trunc(col);
  if (index < 1) return new ErrorValue(VALUE);
  if (index > table.width) return new ErrorValue(REF);
  let approximate: boolean | ErrorValue = true;
  if (args.length > 3 && !args[3]!.isEmpty) {
    approximate = toBool(args[3]!.scalar());
    if (approximate instanceof ErrorValue) return approximate;
  }
  if (wanted === BLANK) return new ErrorValue(NA);
  let found: number | null = null;
  for (let i = 0; i < table.rows.length; i += 1) {
    const key = table.rows[i]![0]!;
    if (!sameType(key, wanted)) continue;
    const order = compare(key, wanted);
    if (!approximate) {
      if (order === 0) {
        found = i;
        break;
      }
    } else {
      if (order > 0) break;
      found = i;
    }
  }
  if (found === null) return new ErrorValue(NA);
  return table.rows[found]![index - 1]!;
}

function vector(value: Value): Scalar[] | null {
  if (!(value instanceof RangeValue)) return [value];
  if (value.height === 1) return [...value.rows[0]!];
  if (value.width === 1) return value.rows.map((row) => row[0]!);
  return null;
}

function xlookup(args: Arg[]): Value {
  const wanted = args[0]!.scalar();
  if (wanted instanceof ErrorValue) return wanted;
  const lookupRaw = args[1]!.value();
  const resultRaw = args[2]!.value();
  if (lookupRaw instanceof ErrorValue) return lookupRaw;
  if (resultRaw instanceof ErrorValue) return resultRaw;
  const keys = vector(lookupRaw);
  const results = vector(resultRaw);
  if (!keys || !results || keys.length !== results.length) return new ErrorValue(VALUE);
  const modes: number[] = [];
  for (const [position, fallback] of [
    [4, 0],
    [5, 1],
  ] as const) {
    if (args.length > position && !args[position]!.isEmpty) {
      const mode = toNumber(args[position]!.scalar());
      if (mode instanceof ErrorValue) return mode;
      modes.push(Math.trunc(mode));
    } else modes.push(fallback);
  }
  const [matchMode, searchMode] = modes as [number, number];
  if (![0, -1, 1].includes(matchMode) || ![1, -1].includes(searchMode)) {
    return new ErrorValue(VALUE);
  }
  const order = keys.map((_, i) => i);
  if (searchMode === -1) order.reverse();
  let best: number | null = null;
  for (const i of order) {
    const key = keys[i]!;
    if (!sameType(key, wanted)) continue;
    const cmp = compare(key, wanted);
    if (cmp === 0) {
      best = i;
      break;
    }
    if (matchMode === -1 && cmp < 0) {
      if (best === null || compare(key, keys[best]!) > 0) best = i;
    } else if (matchMode === 1 && cmp > 0) {
      if (best === null || compare(key, keys[best]!) < 0) best = i;
    }
  }
  if (best === null) {
    if (args.length > 3 && !args[3]!.isEmpty) return args[3]!.value();
    return new ErrorValue(NA);
  }
  return results[best]!;
}

for (const spec of [
  { name: "SUM", minArgs: 1, maxArgs: null, impl: sum },
  { name: "SUMIF", minArgs: 2, maxArgs: 3, impl: sumif },
  { name: "AVERAGE", minArgs: 1, maxArgs: null, impl: average },
  { name: "COUNT", minArgs: 1, maxArgs: null, impl: count },
  { name: "COUNTA", minArgs: 1, maxArgs: null, impl: counta },
  {
    name: "MIN",
    minArgs: 1,
    maxArgs: null,
    impl: minMax((v) => v.reduce((a, b) => (b < a ? b : a))),
  },
  {
    name: "MAX",
    minArgs: 1,
    maxArgs: null,
    impl: minMax((v) => v.reduce((a, b) => (b > a ? b : a))),
  },
  { name: "ABS", minArgs: 1, maxArgs: 1, impl: abs },
  { name: "ROUND", minArgs: 2, maxArgs: 2, impl: round },
  { name: "IF", minArgs: 2, maxArgs: 3, impl: iff },
  { name: "IFERROR", minArgs: 2, maxArgs: 2, impl: iferror },
  { name: "AND", minArgs: 1, maxArgs: null, impl: and },
  { name: "OR", minArgs: 1, maxArgs: null, impl: or },
  { name: "NOT", minArgs: 1, maxArgs: 1, impl: not },
  { name: "VLOOKUP", minArgs: 3, maxArgs: 4, impl: vlookup },
  { name: "XLOOKUP", minArgs: 3, maxArgs: 6, impl: xlookup },
] satisfies FunctionSpec[]) {
  register(spec);
}

/** The ledger functions (L-02, docs/architecture/sheets-ledger-functions.md): server-only — the
 * browser never evaluates them and shows the value the server stored (`v`). */
const serverOnly: Impl = () => new ErrorValue(NA);
for (const [name, minArgs, maxArgs] of [
  ["GL", 3, 4],
  ["GLBAL", 2, 3],
  ["TB", 2, 3],
  ["GLTAX", 3, 3],
  ["ASSETNBV", 2, 3],
] as const) {
  register({ name, minArgs, maxArgs, impl: serverOnly, server: true });
}

/** Whether `name` is a ledger function (evaluated by the server only). */
export const isServerFunction = (name: string) => Boolean(FUNCTIONS.get(name)?.server);

/**
 * Pure helpers of the assembly screens (H-08-T08, T09): decimal strings in, decimal strings out
 * (BigInt arithmetic, no binary floating point). The server is the reference: these only shape
 * what the screens show before it answers (gross quantity of an edited line, labour default,
 * indicator state, the client checks of the component grid).
 */
import { subtractDecimals } from "@numo9/ui";

import type { Bom, MaxBuildable } from "./assemblyApi";

const DECIMAL = /^\d+(\.\d+)?$/;

function scaled(value: string): { n: bigint; places: number } | null {
  const text = value.trim();
  if (!DECIMAL.test(text)) return null;
  const [int = "0", frac = ""] = text.split(".");
  return { n: BigInt(int + frac), places: frac.length };
}

function render(n: bigint, places: number): string {
  if (places === 0) return n.toString();
  const text = n.toString().padStart(places + 1, "0");
  return `${text.slice(0, -places)}.${text.slice(-places)}`;
}

/** Round a non-negative scaled value half up to `to` places. */
function round(n: bigint, places: number, to: number, up = false): bigint {
  if (places <= to) return n * 10n ** BigInt(to - places);
  const div = 10n ** BigInt(places - to);
  const q = n / div;
  const r = n % div;
  if (up) return r > 0n ? q + 1n : q;
  return r * 2n >= div ? q + 1n : q;
}

/** "6.000000" → "6", "0.2550" → "0.255". */
export function trimDecimal(value: string): string {
  if (!value.includes(".")) return value;
  const out = value.replace(/0+$/, "").replace(/\.$/, "");
  return out === "" ? "0" : out;
}

/** qty × (1 + scrap %) to six decimals, half up (the line's gross quantity per unit). */
export function grossQty(qty: string, scrapPct: string): string | null {
  const q = scaled(qty);
  const s = scaled(scrapPct.trim() === "" ? "0" : scrapPct);
  if (!q || !s) return null;
  // q × (100 + s) / 100
  const factor = 100n * 10n ** BigInt(s.places) + s.n;
  const product = q.n * factor;
  const places = q.places + s.places + 2;
  return trimDecimal(render(round(product, places, 6), 6));
}

/** a × b rounded half up to cents (labour per unit × quantity). */
export function multiplyMoney(a: string, b: string): string | null {
  const x = scaled(a);
  const y = scaled(b);
  if (!x || !y) return null;
  return render(round(x.n * y.n, x.places + y.places, 2), 2);
}

/** a + b to cents. */
export function addMoney(a: string, b: string): string | null {
  const x = scaled(a);
  const y = scaled(b);
  if (!x || !y) return null;
  return render(round(x.n, x.places, 2) + round(y.n, y.places, 2), 2);
}

/** a ÷ b to six decimals, half up (cost per unit); null when b is zero or not a number. */
export function divideCost(a: string, b: string): string | null {
  const x = scaled(a);
  const y = scaled(b);
  if (!x || !y || y.n === 0n) return null;
  // (x.n / 10^xp) / (y.n / 10^yp) at 7 places, then round to 6.
  const num = x.n * 10n ** BigInt(y.places + 7);
  const den = y.n * 10n ** BigInt(x.places);
  return trimDecimal(render(round(num / den, 7, 6), 6));
}

/** Whether decimal `a` < decimal `b` (both non-negative). */
export function lessThan(a: string, b: string): boolean {
  const x = scaled(a);
  const y = scaled(b);
  if (!x || !y) return false;
  const places = Math.max(x.places, y.places);
  return round(x.n, x.places, places) < round(y.n, y.places, places);
}

/** A quantity above zero with at most six decimals. */
export function validQty(value: string): boolean {
  const q = scaled(value);
  return q !== null && q.places <= 6 && q.n > 0n;
}

/** A scrap % in [0, 100) with at most two decimals (empty = 0). */
export function validScrap(value: string): boolean {
  if (value.trim() === "") return true;
  const s = scaled(value);
  return s !== null && s.places <= 2 && s.n < 100n * 10n ** BigInt(s.places);
}

/**
 * The indicator's state (wireframe H-08.3 marker 1): green when the stock is enough for the
 * wanted quantity, amber when fewer can be built, red when none, grey without an active bill.
 */
export type IndicatorState = "enough" | "fewer" | "none" | "unlimited" | "noBill";

export function indicatorState(max: MaxBuildable | null, wanted: string): IndicatorState {
  if (!max) return "noBill";
  if (max.quantity === null) return "unlimited";
  if (max.quantity === "0") return "none";
  return lessThan(max.quantity, validQty(wanted) ? wanted : "1") ? "fewer" : "enough";
}

export interface GridRow {
  key: string;
  component: string | null;
  qty: string;
  scrap: string;
}

export type GridProblem =
  | { kind: "missing"; line: number }
  | { kind: "qty"; line: number }
  | { kind: "scrap"; line: number }
  | { kind: "duplicate"; line: number; component: string };

/** The client checks of a draft's grid (the server checks everything again, cycles included). */
export function gridProblems(rows: readonly GridRow[]): GridProblem[] {
  const out: GridProblem[] = [];
  const seen = new Set<string>();
  rows.forEach((row, index) => {
    const line = index + 1;
    if (!row.component) out.push({ kind: "missing", line });
    else if (seen.has(row.component))
      out.push({ kind: "duplicate", line, component: row.component });
    else seen.add(row.component);
    if (!validQty(row.qty)) out.push({ kind: "qty", line });
    if (!validScrap(row.scrap)) out.push({ kind: "scrap", line });
  });
  return out;
}

/** The active version with the latest effective date on or before `day` (the one in force). */
export function versionInForce(boms: readonly Bom[], day: string): Bom | null {
  let found: Bom | null = null;
  for (const bom of boms)
    if (
      bom.status === "active" &&
      bom.effective_from <= day &&
      (!found || bom.effective_from > found.effective_from)
    )
      found = bom;
  return found;
}

/** A component's availability on the build: OK, short (blocks) or back-order (doesn't). */
export function availability(
  needed: string,
  onHand: string,
  backorder: boolean,
): { state: "ok" | "short" | "backorder"; missing: string } {
  const held = onHand.startsWith("-") ? "0" : onHand;
  if (!lessThan(held, needed)) return { state: "ok", missing: "0" };
  const missing = trimDecimal(subtractDecimals(needed, held, 6));
  return { state: backorder ? "backorder" : "short", missing };
}

/**
 * Ledger functions in the workspace (L-02, docs/architecture/sheets-ledger-functions.md): the
 * formulas the "Insert ledger value" dialog writes, date presets, the drill-down target of a GL
 * cell and which cells hold ledger formulas (stale indicator).
 */
import { isFormulaCell, type StoredCell } from "./engine/cells";
import { ParseError, type Node } from "./engine/parser";
import { parsed } from "./engine/workbook";

export type LedgerKind = "movement" | "balance" | "range";
export type LedgerBook = "accounting" | "tax" | "both";
export type DatePreset = "this_month" | "last_month" | "this_year" | "last_year" | "custom";

export interface LedgerSpec {
  kind: LedgerKind;
  /** One account code (movement, balance) or the low / high codes of a range. */
  code?: string;
  low?: string;
  high?: string;
  from: string;
  to: string;
  book: LedgerBook;
}

const iso = (day: Date) =>
  `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;

/** First and last day (ISO) of a preset, counted from `today`. */
export function presetRange(preset: DatePreset, today: Date): { from: string; to: string } | null {
  const y = today.getFullYear();
  const m = today.getMonth();
  switch (preset) {
    case "this_month":
      return { from: iso(new Date(y, m, 1)), to: iso(new Date(y, m + 1, 0)) };
    case "last_month":
      return { from: iso(new Date(y, m - 1, 1)), to: iso(new Date(y, m, 0)) };
    case "this_year":
      return { from: iso(new Date(y, 0, 1)), to: iso(new Date(y, 11, 31)) };
    case "last_year":
      return { from: iso(new Date(y - 1, 0, 1)), to: iso(new Date(y - 1, 11, 31)) };
    default:
      return null;
  }
}

const text = (value: string) => `"${value.replace(/"/g, '""')}"`;

/** The formula the dialog inserts; null while something is missing or invalid. */
export function ledgerFormula(spec: LedgerSpec): string | null {
  const date = /^\d{4}-\d{2}-\d{2}$/;
  const book = spec.book === "accounting" ? "" : `,${text(spec.book)}`;
  if (spec.kind === "range") {
    const low = spec.low?.trim();
    const high = spec.high?.trim();
    if (!low || !high || !date.test(spec.to)) return null;
    return `=TB(${text(`${low}:${high}`)},${text(spec.to)}${book})`;
  }
  const code = spec.code?.trim();
  if (!code || !date.test(spec.to)) return null;
  if (spec.kind === "balance") return `=GLBAL(${text(code)},${text(spec.to)}${book})`;
  if (!date.test(spec.from) || spec.from > spec.to) return null;
  return `=GL(${text(code)},${text(spec.from)},${text(spec.to)}${book})`;
}

const LEDGER = new Set(["GL", "GLBAL", "TB", "GLTAX", "ASSETNBV"]);

function walk(node: Node, found: (name: string) => void): void {
  switch (node.kind) {
    case "call":
      found(node.name);
      for (const arg of node.args) walk(arg, found);
      break;
    case "unary":
    case "percent":
      walk(node.operand, found);
      break;
    case "binary":
      walk(node.left, found);
      walk(node.right, found);
      break;
    default:
      break;
  }
}

/** Whether a stored cell's formula calls a ledger function. */
export function isLedgerCell(cell: StoredCell | undefined): boolean {
  if (!isFormulaCell(cell)) return false;
  const node = parsed(cell.f);
  if (node instanceof ParseError) return false;
  let hit = false;
  walk(node, (name) => {
    if (LEDGER.has(name)) hit = true;
  });
  return hit;
}

export interface DrillTarget {
  account: string;
  from?: string;
  to: string;
  book: LedgerBook;
}

const SERIAL_EPOCH = Date.UTC(1899, 11, 30);

function dateText(node: Node): string | null {
  if (node.kind === "str" && /^\d{4}-\d{2}-\d{2}$/.test(node.value.trim()))
    return node.value.trim();
  if (node.kind === "num" && node.value >= 1) {
    return new Date(SERIAL_EPOCH + Math.floor(node.value) * 86_400_000).toISOString().slice(0, 10);
  }
  return null;
}

/**
 * Where a ledger cell drills to (L-02-T08): a formula that is one GL / GLBAL / TB call on one
 * literal account code with literal dates opens Account transactions for that account, period and
 * book. Null for anything else (ranges, codes from cells, other formulas).
 */
export function drillTarget(cell: StoredCell | undefined): DrillTarget | null {
  if (!isFormulaCell(cell)) return null;
  const node = parsed(cell.f);
  if (node instanceof ParseError || node.kind !== "call") return null;
  const name = node.name;
  if (name !== "GL" && name !== "GLBAL" && name !== "TB") return null;
  const [account, ...rest] = node.args;
  if (account?.kind !== "str") return null;
  const code = account.value.trim();
  if (!code || code === "*" || code.includes(":")) return null;
  const dates = name === "GL" ? 2 : 1;
  const days = rest.slice(0, dates).map(dateText);
  if (days.length < dates || days.some((d) => d === null)) return null;
  const bookNode = rest[dates];
  let book: LedgerBook = "accounting";
  if (bookNode && bookNode.kind === "str") {
    const wanted = bookNode.value.trim().toLowerCase();
    if (wanted === "tax" || wanted === "both" || wanted === "accounting") book = wanted;
    else if (wanted) return null;
  } else if (bookNode && bookNode.kind !== "empty") return null;
  return name === "GL"
    ? { account: code, from: days[0]!, to: days[1]!, book }
    : { account: code, to: days[0]!, book };
}

/** The Account transactions report for a drill target (K-02, `/o/:org/reports/…`). */
export function drillHref(org: string, target: DrillTarget): string {
  const params = new URLSearchParams({ account: target.account, date_to: target.to });
  // A balance starts at the beginning of the books.
  params.set("date_from", target.from ?? "1900-01-01");
  // "both" (lines common to the two books) has no report book: show the accounting book.
  params.set("book", target.book === "tax" ? "tax" : "accounting");
  return `/o/${encodeURIComponent(org)}/reports/account_transactions?${params}`;
}

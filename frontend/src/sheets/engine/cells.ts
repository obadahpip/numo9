/**
 * Cell addresses and the stored cell form (spec §1). Mirror of backend/numo9/sheets/cells.py.
 */
import type { JsonValue } from "./values";

/** Sheet limits (spec §1): 10,000 rows × 200 columns (A1 … GR10000). */
export const MAX_ROWS = 10_000;
export const MAX_COLS = 200;
export const FORMATS = ["general", "number", "currency", "percent", "date", "text"] as const;
export type CellFormat = (typeof FORMATS)[number];

export interface CellComment {
  text: string;
  by?: string;
  at?: string;
}

/** A stored cell object (`f` formula, `v` value, `z` format, `c` comment, `a` accounts). */
export interface CellObject {
  f?: string;
  v?: JsonValue;
  z?: CellFormat;
  c?: CellComment;
  /** Accounts a ledger formula names, by id (written by the server, L-02-T03). */
  a?: Record<string, string>;
}

/** A stored cell: a literal scalar or an object. */
export type StoredCell = number | string | boolean | CellObject;
export type Cells = Record<string, StoredCell>;

const ADDRESS = /^([A-Z]{1,3})([1-9][0-9]{0,6})$/;

export function columnLetters(number: number): string {
  let letters = "";
  let n = number;
  while (n > 0) {
    const rest = (n - 1) % 26;
    letters = String.fromCharCode(65 + rest) + letters;
    n = Math.floor((n - 1) / 26);
  }
  return letters;
}

export function columnIndex(letters: string): number {
  let number = 0;
  for (const letter of letters) number = number * 26 + (letter.charCodeAt(0) - 64);
  return number;
}

/** 1-based `(row, col)` → `"B3"`. */
export function address(row: number, col: number): string {
  return `${columnLetters(col)}${row}`;
}

/** `"B3"` → `[3, 2]`; null when malformed or outside the sheet. */
export function parseAddress(where: string): [number, number] | null {
  const match = ADDRESS.exec(where);
  if (!match) return null;
  const row = Number(match[2]);
  const col = columnIndex(match[1]!);
  if (row > MAX_ROWS || col > MAX_COLS) return null;
  return [row, col];
}

export function isFormulaCell(cell: StoredCell | undefined): cell is CellObject & { f: string } {
  return typeof cell === "object" && cell !== null && typeof cell.f === "string";
}

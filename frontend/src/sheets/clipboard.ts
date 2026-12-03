/**
 * Clipboard (L-01-T11): paste from Excel and Google Sheets — TSV (text/plain, both apps put it on
 * the clipboard; quoted cells may hold tabs, line breaks and "" quotes) or, when there's no text,
 * the first HTML table (text/html; colspans become blank cells). Each pasted text is read like a
 * typed entry (`parseInput`: numbers and dates per locale, =formulas). Copy puts the range as TSV
 * of what you'd edit (formulas stay formulas in Excel too) and as an HTML table of what you see.
 *
 * A paste is one undo step and one autosave patch; 10,000 cells paste in well under a second
 * (e2e/sheets-paste.spec.ts).
 */
import type { AppLocale } from "@numo9/ui";

import { MAX_COLS, MAX_ROWS, address, type CellFormat, type StoredCell } from "./engine/cells";
import type { JsonValue, Scalar } from "./engine/values";
import { displayValue, editText, parseInput } from "./format";
import type { SheetDocument } from "./document";

/** Rows of cells from TSV (Excel / Google Sheets text/plain). */
export function parseTsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let i = 0;
  let quoted = false;
  let atStart = true;
  while (i < text.length) {
    const ch = text[i]!;
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          cell += '"';
          i += 2;
          continue;
        }
        quoted = false;
        i += 1;
        continue;
      }
      cell += ch;
      i += 1;
      continue;
    }
    if (ch === '"' && atStart) {
      quoted = true;
      atStart = false;
      i += 1;
      continue;
    }
    if (ch === "\t") {
      row.push(cell);
      cell = "";
      atStart = true;
      i += 1;
      continue;
    }
    if (ch === "\r" || ch === "\n") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
      atStart = true;
      i += ch === "\r" && text[i + 1] === "\n" ? 2 : 1;
      continue;
    }
    cell += ch;
    atStart = false;
    i += 1;
  }
  if (cell !== "" || row.length) {
    row.push(cell);
    rows.push(row);
  }
  return rows;
}

/** Rows of cells from the first HTML table (text/html from Excel / Google Sheets). */
export function parseHtmlTable(html: string): string[][] {
  const doc = new DOMParser().parseFromString(html, "text/html");
  const table = doc.querySelector("table");
  if (!table) return [];
  return [...table.querySelectorAll("tr")].map((tr) => {
    const cells: string[] = [];
    for (const td of tr.querySelectorAll("td, th")) {
      const text = (td.textContent ?? "").replace(/ /g, " ").trim();
      cells.push(text);
      const span = Number(td.getAttribute("colspan") ?? 1);
      for (let s = 1; s < span; s += 1) cells.push("");
    }
    return cells;
  });
}

export interface PastePlan {
  cells: { cell: string; value: StoredCell | undefined }[];
  rows: number;
  cols: number;
  /** Rows / columns that fell outside the sheet (10,000 × 200). */
  clipped: boolean;
}

/** The cells a paste at (row, col) sets (0-based), each read like a typed entry. */
export function planPaste(
  data: { text: string; html?: string },
  at: { row: number; col: number },
  locale: AppLocale,
  existing: (where: string) => StoredCell | undefined = () => undefined,
): PastePlan {
  const grid = data.text ? parseTsv(data.text) : data.html ? parseHtmlTable(data.html) : [];
  const cells: PastePlan["cells"] = [];
  let clipped = false;
  let width = 0;
  grid.forEach((line, r) => {
    const row = at.row + r;
    if (row >= MAX_ROWS) {
      clipped = true;
      return;
    }
    width = Math.max(width, line.length);
    line.forEach((text, c) => {
      const col = at.col + c;
      if (col >= MAX_COLS) {
        clipped = true;
        return;
      }
      const where = address(row + 1, col + 1);
      const before = existing(where);
      const comment = typeof before === "object" ? before.c : undefined;
      const parsed = parseInput(text, locale);
      let value: StoredCell | undefined;
      if (parsed.kind === "formula") value = { f: parsed.formula };
      else if (parsed.kind === "value") {
        value = parsed.format ? { v: parsed.value, z: parsed.format } : parsed.value;
      }
      if (comment)
        value = {
          ...(typeof value === "object" ? value : value === undefined ? {} : { v: value }),
          c: comment,
        };
      cells.push({ cell: where, value });
    });
  });
  return { cells, rows: grid.length, cols: width, clipped };
}

const escapeHtml = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const tsvCell = (text: string) => (/[\t\n\r"]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text);

/** Copy a range (0-based, inclusive) of a tab: TSV of the edit text, HTML of the display. */
export function copyRange(
  doc: SheetDocument,
  tab: string,
  range: { top: number; left: number; bottom: number; right: number },
  locale: AppLocale,
): { text: string; html: string } {
  const lines: string[] = [];
  const rows: string[] = [];
  for (let r = range.top; r <= range.bottom; r += 1) {
    const texts: string[] = [];
    const tds: string[] = [];
    for (let c = range.left; c <= range.right; c += 1) {
      const where = address(r + 1, c + 1);
      const cell = doc.cell(tab, where);
      texts.push(tsvCell(editText(cell, locale)));
      let value: Scalar | JsonValue | undefined;
      let format: CellFormat | undefined;
      if (typeof cell === "object") {
        value = cell.f ? doc.value(tab, where) : cell.v;
        format = cell.z;
      } else value = cell;
      tds.push(`<td>${escapeHtml(displayValue(value, format, locale).text)}</td>`);
    }
    lines.push(texts.join("\t"));
    rows.push(`<tr>${tds.join("")}</tr>`);
  }
  return { text: lines.join("\n"), html: `<table>${rows.join("")}</table>` };
}

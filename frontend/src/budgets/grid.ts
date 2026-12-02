/**
 * Budget grid ⇄ LineGrid lines (K-04-T06): one line per account × project, a money cell per
 * month (`m0` … `m11`), the row total calculated (never typed). Pure functions, tested alone.
 */
import { sumDecimals, subtractDecimals, type DocumentLine } from "@numo9/ui";

import type { Grid, GridRowInput } from "./api";

export interface BudgetLine extends DocumentLine {
  account: string;
  accountLabel: string;
  accountType: "revenue" | "expense";
  project: string;
  projectLabel: string;
  total: string;
}

/** A row to add: the account and project (no amounts yet). */
export interface NewRow {
  account: string;
  accountLabel: string;
  accountType: "revenue" | "expense";
  project: string;
  projectLabel: string;
}

export const monthKey = (index: number) => `m${index}`;

/** The id of a row: its account and project codes. */
export const rowId = (account: string, project: string | null | undefined) =>
  `${account}|${project ?? ""}`;

const DECIMAL = /^-?\d+(\.\d+)?$/;

/** A line's month values (null for an empty or unreadable cell). */
export function monthValues(line: DocumentLine, months: number): (string | null)[] {
  return Array.from({ length: months }, (_, i) => {
    const value = line[monthKey(i)];
    return typeof value === "string" && DECIMAL.test(value) ? value : null;
  });
}

export function withTotal(line: BudgetLine, months: number): BudgetLine {
  return { ...line, total: sumDecimals(monthValues(line, months)) };
}

export function toLines(grid: Grid): BudgetLine[] {
  return grid.rows.map((row) => {
    const line: BudgetLine = {
      id: rowId(row.account.code, row.project?.code),
      account: row.account.code,
      accountLabel: `${row.account.code} · ${row.account.name}`,
      accountType: row.account.type,
      project: row.project?.code ?? "",
      projectLabel: row.project ? row.project.code : "",
      total: row.total,
    };
    row.amounts.forEach((amount, i) => {
      line[monthKey(i)] = amount;
    });
    return line;
  });
}

export function toRows(lines: readonly BudgetLine[], months: number): GridRowInput[] {
  return lines.map((line) => ({
    account: line.account,
    project: line.project || null,
    amounts: monthValues(line, months).map((v) => v ?? "0"),
  }));
}

/** Month totals of revenue, expenses and net (revenue − expenses) and their year totals. */
export function gridTotals(lines: readonly BudgetLine[], months: number) {
  const column = (kind: "revenue" | "expense", i: number) =>
    sumDecimals(lines.filter((l) => l.accountType === kind).map((l) => monthValues(l, months)[i]));
  const revenue = Array.from({ length: months }, (_, i) => column("revenue", i));
  const expenses = Array.from({ length: months }, (_, i) => column("expense", i));
  const net = revenue.map((r, i) => subtractDecimals(r, expenses[i] ?? "0"));
  return {
    revenue,
    expenses,
    net,
    netTotal: sumDecimals(net),
  };
}

/** Put proposed amounts (a fill preview) into the lines they belong to. */
export function applyAmounts(
  lines: readonly BudgetLine[],
  proposed: readonly { account: string; project: string | null; amounts: string[] }[],
  months: number,
): BudgetLine[] {
  const byId = new Map(proposed.map((p) => [rowId(p.account, p.project), p.amounts]));
  return lines.map((line) => {
    const amounts = byId.get(line.id);
    if (!amounts) return line;
    const next: BudgetLine = { ...line };
    amounts.forEach((amount, i) => {
      next[monthKey(i)] = amount;
    });
    return withTotal(next, months);
  });
}

/** Add empty rows for account × project pairs not in the grid yet (revenue first, by code). */
export function addRows(
  lines: readonly BudgetLine[],
  added: readonly NewRow[],
  months: number,
): BudgetLine[] {
  const known = new Set(lines.map((l) => l.id));
  const fresh = added
    .map((row) => {
      const line: BudgetLine = { ...row, id: rowId(row.account, row.project), total: "0.00" };
      for (let i = 0; i < months; i++) line[monthKey(i)] = "0.00";
      return line;
    })
    .filter((line) => !known.has(line.id));
  return [...lines, ...fresh].sort((a, b) =>
    a.accountType !== b.accountType
      ? a.accountType === "revenue"
        ? -1
        : 1
      : a.account.localeCompare(b.account) || a.project.localeCompare(b.project),
  );
}

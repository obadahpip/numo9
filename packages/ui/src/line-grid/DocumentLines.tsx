"use client";

import { useMemo, useState } from "react";

import type { AppLocale } from "../format/locale";
import { parseMoney } from "../format/parse";
import {
  AccountPicker,
  allowedInContext,
  type AccountType,
  type PickerAccount,
} from "../pickers/AccountPicker";
import {
  TaxCodePicker,
  taxCodeOffered,
  type PickerTaxCode,
  type TaxCodeSide,
  type TaxCodeType,
} from "../pickers/TaxCodePicker";
import { ItemPicker, type PickerItem } from "../pickers/ItemPicker";
import { parseQuantity, unitLookup, type PickerUnit } from "../units/quantity";
import { UnitPicker } from "../units/UnitPicker";
import { ProjectPicker, projectOffered, type PickerProject } from "../pickers/ProjectPicker";
import { useOptionalToast } from "../primitives/Toast";
import { Tooltip } from "../primitives/Tooltip";
import {
  LineGrid,
  type ColumnStore,
  type DocumentLine,
  type LineColumn,
  type LineGridLabels,
} from "./LineGrid";

/** A line of a sales or purchase document (D-01): what the person types. */
export interface DocumentGridLine extends DocumentLine {
  item: string;
  description: string;
  /** Decimal string, up to 4 decimals. */
  quantity: string;
  unitPrice: string | null;
  /** "10%" (percent) or "5.00" (amount); empty: none. */
  discount: string;
  account: string | null;
  taxCode: string | null;
  /** The unit the quantity and price are entered in (H-02): a unit id; empty: the default. */
  unit?: string | null;
  /** The line's project id (J-01-T08); empty: none. */
  project?: string | null;
}

/**
 * Units of a line (H-02-T13), per line id, worked out by the document from the line's item:
 * a note per unit id ("1 box = 12 ea", "base unit"), the units without a path to the item's
 * base unit, and the base quantity to show ("24 ea").
 */
export interface DocumentLineUnits {
  notes?: Readonly<Record<string, string>>;
  unavailable?: readonly string[];
  baseQty?: string;
}

/** The server's (or the mirror's) figures for a line: shown in Tax amount and Amount. */
export interface DocumentLineAmounts {
  tax: string;
  amount: string;
}

export interface DocumentLinesLabels extends LineGridLabels {
  item: string;
  description: string;
  quantity: string;
  unitPrice: string;
  discount: string;
  account: string;
  taxCode: string;
  taxAmount: string;
  amount: string;
  noAccounts: string;
  noTaxCodes: string;
  accountTypes: Record<AccountType, string>;
  taxTypes: Record<TaxCodeType, string>;
  taxDefault: string;
  taxOthers: string;
  taxExpired: string;
  /** Accessible name of the "why this tax" button: (line) → "Why this tax code, line 2". */
  taxWhy: (line: number) => string;
  /** The "auto" chip of a line whose tax code is the default (G-02-T07). */
  taxAuto?: string;
  /** The override dot's action: (line) → "Changed from the default, line 2: reset it". */
  taxReset?: (line: number) => string;
  duplicated: (line: number) => string;
  /** Undo toast after a delete: (line) → "Line 3 deleted". */
  lineRemoved: (line: number) => string;
  undo: string;
  /** How else to undo, for screen readers: "Add the line again". */
  undoAlt: string;
  /** Item picker (H-01-T20): nothing matches the typed text. */
  noItems?: string;
  /** Item picker type badges (H-01-T20). */
  itemTypes?: Record<PickerItem["type"], string>;
  /** Unit column (H-02-T13). */
  unit?: string;
  /** Base quantity column (H-02-T13). */
  baseQty?: string;
  /** Unit picker note of a unit without a path to the item's base unit. */
  noConversion?: string;
  /** A unit typed in the quantity that isn't in the catalogue: (unit) → message. */
  unknownUnit?: (unit: string) => string;
  /** The optional Project column (J-01-T08): header, no match, on-hold badge. */
  project?: string;
  noProjects?: string;
  projectOnHold?: string;
}

export interface DocumentLinesProps {
  lines: DocumentGridLine[];
  onChange: (lines: DocumentGridLine[]) => void;
  side: TaxCodeSide;
  /** Document date (YYYY-MM-DD). */
  date: string;
  accounts: readonly PickerAccount[];
  taxCodes: readonly PickerTaxCode[];
  /** Figures per line id (Tax amount, Amount). */
  amounts?: Readonly<Record<string, DocumentLineAmounts>>;
  /** Why a line has its tax code, per line id: "Ontario customer → HST 13 %" (D-01-T12, G-02). */
  taxWhy?: Readonly<Record<string, string>>;
  /** Each line account's default tax code key (G-01-T09), listed first in the tax picker. */
  accountDefaults?: Readonly<Record<string, string>>;
  /** Lines whose tax code is the resolver's default, per line id: the "auto" chip (G-02-T07). */
  taxAuto?: Readonly<Record<string, boolean>>;
  /** Lines whose tax code was changed from the default: the override dot (G-02-T07). */
  taxOverridden?: Readonly<Record<string, boolean>>;
  /** The override dot resets the line to its default tax code. */
  onResetTax?: (lineId: string) => void;
  labels: DocumentLinesLabels;
  locale: AppLocale;
  currency?: string;
  readOnly?: boolean;
  defaultHiddenColumns?: string[];
  /** Keeps the person's column choice (`localColumnStore("numo9.lines.<user>.sales")`). */
  columnStore?: ColumnStore;
  /**
   * Cells the server refused (D-01-T06 `problems`), per line id: grid column ids (`account`,
   * `taxCode`…). Flagged until the next calculation.
   */
  problems?: Readonly<Record<string, readonly string[]>>;
  /**
   * Bank mode (spend / receive money, F-01-T10): a line is an amount, not a quantity × price —
   * no Item, Quantity or Discount columns; the amount typed is the line's Amount (headed
   * `labels.amount`; quantity stays 1) and accounts follow the `bank` context's side rules
   * through `side` as usual.
   */
  bank?: boolean;
  /**
   * Columns a document adds after Tax code, before the calculated Tax amount and Amount — the
   * quote editor's "Optional" toggle and "Alternative group" picker (D-02-T12). Their values are
   * fields of the line (`line[column.id]`), kept through edits like the typed ones.
   */
  extraColumns?: readonly LineColumn[];
  /**
   * The catalog (H-01-T20): the Item column becomes a picker of these items (line.item is the
   * item id); picking one calls `onItemPick`, where the document fills the line's description,
   * account, tax code and price from the price resolver.
   */
  items?: readonly PickerItem[];
  onItemPick?: (lineId: string, item: PickerItem | null) => void;
  /** A short note under a line's item, per line id (tracked stock: "Stock moves on approval"). */
  itemHints?: Readonly<Record<string, string>>;
  /**
   * Units of measure (H-02-T13): a Unit column after Qty (a picker of these units) and a Base
   * qty column; the quantity cell also reads "2 box" / "2bx" — on leaving the cell (Tab, Enter,
   * a click elsewhere), a recognised unit moves into the Unit column and the number stays; an unknown unit
   * keeps the text and flags the cell.
   */
  units?: readonly PickerUnit[];
  /** Per line id: conversions, units without a path and the base quantity. */
  lineUnits?: Readonly<Record<string, DocumentLineUnits>>;
  /**
   * Projects (J-01-T08): with them the grid has an optional Project column — hidden by default,
   * shown from the column chooser — whose picker offers active and on-hold projects
   * (`line.project` is the project id).
   */
  projects?: readonly PickerProject[];
}

/** Bank mode: the typed amount is the line; item, quantity, discount and the computed amount go. */
const BANK_DROPPED: ReadonlySet<string> = new Set([
  "item",
  "quantity",
  "unit",
  "baseQty",
  "discount",
  "amount",
]);

let counter = 0;
export function newDocumentLine(): DocumentGridLine {
  counter += 1;
  return {
    id: `doc-line-${Date.now().toString(36)}-${counter}`,
    item: "",
    description: "",
    quantity: "1",
    unitPrice: null,
    discount: "",
    account: null,
    taxCode: null,
  };
}

/** "10%" → percent 10; "5" / "5.00" → amount 5.00; "" → none. Unreadable → null. */
export function parseLineDiscount(
  text: string,
): { type: "none" | "amount" | "percent"; value: string } | null {
  const raw = text.trim().replace(/\s/g, "").replace(",", ".");
  if (!raw) return { type: "none", value: "0" };
  const percent = raw.endsWith("%");
  const number = percent ? raw.slice(0, -1) : raw.replace(/^\$/, "");
  if (!/^\d+(\.\d{1,4})?$/.test(number)) return null;
  if (percent && Number(number) > 100) return null;
  return { type: percent ? "percent" : "amount", value: number };
}

const DECIMAL = /^-?\d+(\.\d{1,4})?$/;

/** Find a pasted account by code, then by name (case-insensitive), among those the side allows. */
function matchAccount(
  text: string,
  accounts: readonly PickerAccount[],
  side: TaxCodeSide,
): string | null {
  const wanted = text.trim().toLowerCase();
  const usable = accounts.filter((a) => allowedInContext(a, side) && a.postable !== false);
  const found =
    usable.find((a) => a.code.toLowerCase() === wanted) ??
    usable.find((a) => a.name.toLowerCase() === wanted) ??
    usable.find((a) => `${a.code} ${a.name}`.toLowerCase() === wanted);
  return found?.id ?? null;
}

/** Find a pasted project by code, then by name (case-insensitive), among those offered. */
function matchProject(text: string, projects: readonly PickerProject[]): string | null {
  const wanted = text.trim().toLowerCase();
  const usable = projects.filter(projectOffered);
  const found =
    usable.find((p) => p.code.toLowerCase() === wanted) ??
    usable.find((p) => p.name.toLowerCase() === wanted) ??
    usable.find((p) => `${p.code} ${p.name}`.toLowerCase() === wanted);
  return found?.id ?? null;
}

/** Find a pasted tax code by key, name or detail, among those offered on the side and date. */
function matchTaxCode(
  text: string,
  codes: readonly PickerTaxCode[],
  side: TaxCodeSide,
  date: string,
): string | null {
  const wanted = text.trim().toLowerCase();
  const usable = codes.filter((c) => taxCodeOffered(c, side, date));
  const found = usable.find((c) =>
    [c.code, c.name, c.detail ?? ""].some((v) => v.toLowerCase() === wanted),
  );
  return found?.id ?? null;
}

export interface PastedLines {
  lines: DocumentGridLine[];
  /** Cells that didn't fit, per line id. */
  invalid: Record<string, string[]>;
}

/**
 * Spreadsheet rows pasted at `start` into `columns` (D-01-T15): each cell is read for its column —
 * quantity and discount as numbers, unit price as an amount (forgiving: "$1,200.50"), account by
 * code or name and tax code by key, name or rates, only among those the side and date allow.
 * Rows overwrite the lines from `start` down and add lines past the end. A cell that doesn't fit
 * keeps its text where it can (description, quantity, discount) and is flagged.
 */
export function pasteRows(
  rows: readonly string[][],
  start: number,
  columns: readonly string[],
  current: readonly DocumentGridLine[],
  context: {
    side: TaxCodeSide;
    date: string;
    accounts: readonly PickerAccount[];
    taxCodes: readonly PickerTaxCode[];
    locale: AppLocale;
    projects?: readonly PickerProject[];
  },
): PastedLines {
  const lines = [...current];
  const invalid: Record<string, string[]> = {};
  rows.forEach((cells, offset) => {
    const at = start + offset;
    const line: DocumentGridLine = { ...(lines[at] ?? newDocumentLine()) };
    const bad: string[] = [];
    columns.forEach((column, i) => {
      const raw = cells[i];
      if (raw === undefined) return;
      const text = raw.trim();
      switch (column) {
        case "item":
          line.item = text;
          break;
        case "description":
          line.description = raw;
          break;
        case "quantity":
          line.quantity = text.replace(",", ".");
          if (text && !DECIMAL.test(line.quantity)) bad.push(column);
          break;
        case "unitPrice": {
          const amount = text
            ? parseMoney(text, { locale: context.locale, fractionDigits: 4 })
            : null;
          line.unitPrice = amount;
          if (text && amount === null) bad.push(column);
          break;
        }
        case "discount":
          line.discount = text;
          if (parseLineDiscount(text) === null) bad.push(column);
          break;
        case "account":
          line.account = text ? matchAccount(text, context.accounts, context.side) : null;
          if (text && line.account === null) bad.push(column);
          break;
        case "taxCode":
          line.taxCode = text
            ? matchTaxCode(text, context.taxCodes, context.side, context.date)
            : null;
          if (text && line.taxCode === null) bad.push(column);
          break;
        case "project":
          line.project = text ? matchProject(text, context.projects ?? []) : null;
          if (text && line.project === null) bad.push(column);
          break;
        default:
          break; // calculated columns: pasted values are ignored
      }
    });
    lines[at] = line;
    if (bad.length) invalid[line.id] = bad;
  });
  return { lines, invalid };
}

function mergeFlags(
  a: Readonly<Record<string, readonly string[]>>,
  b: Readonly<Record<string, readonly string[]>>,
): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const source of [a, b]) {
    for (const [id, columns] of Object.entries(source)) {
      out[id] = [...new Set([...(out[id] ?? []), ...columns])];
    }
  }
  return out;
}

/** The server's line problems (`{line, field}`, lines from 1) as flagged grid cells. */
export function problemCells(
  lines: readonly DocumentGridLine[],
  found: readonly { line: number; field: string }[],
): Record<string, string[]> {
  const columns: Record<string, string> = { tax_code: "taxCode", unit_price: "unitPrice" };
  const out: Record<string, string[]> = {};
  for (const problem of found) {
    const line = lines[problem.line - 1];
    if (!line) continue;
    const column = columns[problem.field] ?? problem.field;
    out[line.id] = [...(out[line.id] ?? []), column];
  }
  return out;
}

/**
 * Document line editor (D-01-T11): `LineGrid` configured for invoices, quotes, credit notes and
 * (E-02) bills — Item · Description · Qty · Unit price · Discount · Account · Tax code · Tax amount
 * · Amount. Tax amount and Amount are calculated (server-authoritative, shown from `amounts`).
 * Keyboard as LineGrid, plus Ctrl+D duplicate and Ctrl+Backspace delete with an Undo toast.
 */
export function DocumentLines({
  lines,
  onChange,
  side,
  date,
  accounts,
  taxCodes,
  amounts = {},
  taxWhy = {},
  accountDefaults = {},
  taxAuto = {},
  taxOverridden = {},
  onResetTax,
  labels,
  locale,
  currency = "CAD",
  readOnly = false,
  defaultHiddenColumns = ["item", "discount"],
  columnStore,
  problems = {},
  bank = false,
  extraColumns = [],
  items,
  onItemPick,
  itemHints = {},
  units,
  lineUnits = {},
  projects,
}: DocumentLinesProps) {
  const toast = useOptionalToast();
  const [invalid, setInvalid] = useState<Record<string, string[]>>({});
  const lookup = useMemo(() => (units ? unitLookup(units) : null), [units]);
  const [unknown, setUnknown] = useState<Record<string, string>>({});

  /** Read "2 box" in a line's quantity: the unit moves to the Unit column (H-02-T13). */
  const commitQuantity = (lineId: string, text: string) => {
    if (!lookup || readOnly) return;
    const parsed = parseQuantity(text, lookup);
    const flag = (bad: boolean, typed = "") => {
      setInvalid((flags) => {
        const others = (flags[lineId] ?? []).filter((c) => c !== "quantity");
        const next = { ...flags, [lineId]: bad ? [...others, "quantity"] : others };
        if (!next[lineId]?.length) delete next[lineId];
        return next;
      });
      setUnknown((all) => {
        const rest = { ...all };
        if (bad && typed) rest[lineId] = typed;
        else delete rest[lineId];
        return rest;
      });
    };
    if (!parsed.ok) {
      flag(text.trim() !== "", parsed.error === "unknown_unit" ? parsed.typed : "");
      return;
    }
    flag(false);
    if (!parsed.unit && parsed.quantity === text.trim()) return;
    onChange(
      lines.map((line) =>
        line.id !== lineId
          ? line
          : {
              ...line,
              quantity: parsed.quantity,
              ...(parsed.unit ? { unit: parsed.unit.id } : {}),
            },
      ),
    );
  };

  const unitColumns: LineColumn[] = units
    ? [
        {
          id: "unit",
          header: labels.unit ?? "",
          kind: "custom",
          width: 112,
          render: ({ id, label, value, onChange: set, onKeyDown, line, invalid: bad }) => {
            const info = lineUnits[line.id];
            return (
              <UnitPicker
                id={id}
                aria-label={label}
                aria-invalid={bad || undefined}
                units={units}
                value={(value as string | null | undefined) || null}
                onChange={(unitId) => set(unitId)}
                notes={info?.notes}
                unavailable={info?.unavailable ? new Set(info.unavailable) : undefined}
                unavailableLabel={labels.noConversion}
                disabled={readOnly}
                onKeyDown={onKeyDown}
              />
            );
          },
        },
        {
          id: "baseQty",
          header: labels.baseQty ?? "",
          kind: "text",
          width: 96,
          readOnly: true,
          optional: true,
        },
      ]
    : [];

  const columns: LineColumn[] = [
    items
      ? {
          id: "item",
          header: labels.item,
          kind: "custom",
          width: 200,
          optional: true,
          render: ({ id, label, value, onChange: set, onKeyDown, line, invalid: bad }) => {
            const hint = itemHints[line.id];
            return (
              <div className="flex flex-col">
                <ItemPicker
                  id={id}
                  aria-label={label}
                  aria-invalid={bad || undefined}
                  items={items}
                  value={(value as string | null) || null}
                  onChange={(itemId, item) => {
                    set(itemId ?? "");
                    onItemPick?.(line.id, item);
                  }}
                  typeLabels={labels.itemTypes ?? { tracked: "", untracked: "", service: "" }}
                  emptyMessage={labels.noItems ?? ""}
                  disabled={readOnly}
                  onKeyDownCapture={onKeyDown}
                />
                {hint ? (
                  <span className="px-2 text-[11px] text-fg-muted" data-item-hint="">
                    {hint}
                  </span>
                ) : null}
              </div>
            );
          },
        }
      : { id: "item", header: labels.item, kind: "text", width: 120, optional: true },
    { id: "description", header: labels.description, kind: "text" },
    {
      id: "quantity",
      header: labels.quantity,
      kind: "custom",
      width: 88,
      render: ({ id, label, value, onChange: set, onKeyDown, line, invalid: bad }) => {
        const typed = unknown[line.id];
        const message = typed && labels.unknownUnit ? labels.unknownUnit(typed) : "";
        return (
          <div className="flex flex-col">
            <input
              id={id}
              aria-label={label}
              aria-invalid={bad || undefined}
              aria-description={message || undefined}
              inputMode={units ? "text" : "decimal"}
              autoComplete="off"
              value={(value as string | undefined) ?? ""}
              readOnly={readOnly}
              onChange={(event) => set(event.target.value)}
              onBlur={(event) => commitQuantity(line.id, event.target.value)}
              onKeyDown={onKeyDown}
              className="min-h-10 w-full rounded-sm border border-transparent bg-transparent px-2 text-end text-sm text-fg tabular-nums hover:border-border focus:border-border-strong focus:bg-surface aria-invalid:border-border-danger"
            />
            {message ? (
              <span className="px-2 text-[11px] text-fg-danger" data-unit-unknown="">
                {message}
              </span>
            ) : null}
          </div>
        );
      },
    },
    ...unitColumns,
    { id: "unitPrice", header: labels.unitPrice, kind: "money", width: 120 },
    {
      id: "discount",
      header: labels.discount,
      kind: "custom",
      width: 96,
      optional: true,
      render: ({ id, label, value, onChange: set, onKeyDown, invalid: bad }) => {
        const text = (value as string | undefined) ?? "";
        return (
          <input
            id={id}
            aria-label={label}
            aria-invalid={bad || parseLineDiscount(text) === null || undefined}
            autoComplete="off"
            value={text}
            readOnly={readOnly}
            placeholder="0%"
            onChange={(event) => set(event.target.value)}
            onKeyDown={onKeyDown}
            className="min-h-10 w-full rounded-sm border border-transparent bg-transparent px-2 text-end text-sm text-fg tabular-nums hover:border-border focus:border-border-strong focus:bg-surface aria-invalid:border-border-danger"
          />
        );
      },
    },
    ...(projects
      ? [
          {
            id: "project",
            header: labels.project ?? "Project",
            kind: "custom",
            width: 200,
            optional: true,
            render: ({ id, label, value, onChange: set, onKeyDown, invalid: bad }) => (
              <ProjectPicker
                id={id}
                aria-label={label}
                aria-invalid={bad || undefined}
                projects={projects}
                value={(value as string | null | undefined) || null}
                onChange={(projectId) => set(projectId)}
                onHoldLabel={labels.projectOnHold}
                emptyMessage={labels.noProjects ?? ""}
                disabled={readOnly}
                onKeyDownCapture={onKeyDown}
              />
            ),
          } satisfies LineColumn,
        ]
      : []),
    {
      id: "account",
      header: labels.account,
      kind: "custom",
      width: 220,
      render: ({ id, label, value, onChange: set, onKeyDown, invalid: bad }) => (
        <AccountPicker
          id={id}
          aria-label={label}
          aria-invalid={bad || undefined}
          accounts={accounts}
          // Sales lines: revenue, other income, deposits — never an expense account (gap-07);
          // purchase lines: expenses and the assets a bill buys. Same rules as the server.
          context={side}
          value={(value as string | null) ?? null}
          onChange={(accountId) => set(accountId)}
          typeLabels={labels.accountTypes}
          emptyMessage={labels.noAccounts}
          disabled={readOnly}
          onKeyDownCapture={onKeyDown}
        />
      ),
    },
    {
      id: "taxCode",
      header: labels.taxCode,
      kind: "custom",
      width: 200,
      render: ({ id, label, value, onChange: set, onKeyDown, line, index, invalid: bad }) => {
        const why = taxWhy[line.id];
        const account = (line as DocumentGridLine).account;
        return (
          <div className="flex items-start gap-1">
            <div className="min-w-0 flex-1">
              <TaxCodePicker
                id={id}
                aria-label={label}
                aria-invalid={bad || undefined}
                codes={taxCodes}
                value={(value as string | null) ?? null}
                onChange={(codeId) => set(codeId)}
                // Only this side's codes, in force on the document date (gap-07, G-01-T08).
                side={side}
                date={date}
                accountDefault={account ? (accountDefaults[account] ?? null) : null}
                typeLabels={labels.taxTypes}
                defaultLabel={labels.taxDefault}
                othersLabel={labels.taxOthers}
                expiredLabel={labels.taxExpired}
                emptyMessage={labels.noTaxCodes}
                disabled={readOnly}
                onKeyDownCapture={onKeyDown}
              />
            </div>
            {taxAuto[line.id] && labels.taxAuto ? (
              <span
                data-tax-auto=""
                className="mt-2 inline-flex shrink-0 items-center rounded-sm bg-surface-muted px-1 text-[10px] font-semibold text-fg-muted uppercase"
              >
                {labels.taxAuto}
              </span>
            ) : null}
            {taxOverridden[line.id] && onResetTax && labels.taxReset && !readOnly ? (
              <button
                type="button"
                data-tax-overridden=""
                aria-label={labels.taxReset(index + 1)}
                onClick={() => onResetTax(line.id)}
                className="mt-2 inline-flex size-6 shrink-0 items-center justify-center rounded-full hover:bg-surface-muted focus-visible:outline-2 focus-visible:outline-border-focus"
              >
                <span aria-hidden="true" className="size-2 rounded-full bg-fg-warning" />
              </button>
            ) : null}
            {why ? (
              <Tooltip content={why}>
                <button
                  type="button"
                  aria-label={labels.taxWhy(index + 1)}
                  aria-description={why}
                  tabIndex={-1}
                  data-tax-why=""
                  className="mt-2 inline-flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-fg-muted hover:bg-surface-muted focus-visible:outline-2 focus-visible:outline-border-focus"
                >
                  <span aria-hidden="true">?</span>
                </button>
              </Tooltip>
            ) : null}
          </div>
        );
      },
    },
    ...extraColumns,
    {
      id: "taxAmount",
      header: labels.taxAmount,
      kind: "money",
      width: 112,
      readOnly: true,
      total: true,
    },
    { id: "amount", header: labels.amount, kind: "money", width: 128, readOnly: true, total: true },
  ];

  const visibleColumns = bank
    ? columns
        .filter((column) => !BANK_DROPPED.has(column.id))
        .map((column) =>
          column.id === "unitPrice" ? { ...column, header: labels.amount, total: true } : column,
        )
    : columns;

  const shown = lines.map((line) => ({
    ...line,
    taxAmount: amounts[line.id]?.tax ?? null,
    amount: amounts[line.id]?.amount ?? null,
    ...(units ? { baseQty: lineUnits[line.id]?.baseQty ?? "" } : {}),
  }));

  const strip = (next: DocumentLine[]): DocumentGridLine[] =>
    next.map((line) => {
      const { taxAmount: _tax, amount: _amount, baseQty: _base, ...rest } = line;
      return rest as DocumentGridLine;
    });

  const change = (next: DocumentLine[]) => {
    const stripped = strip(next);
    // A flagged cell the person edits is no longer flagged.
    setInvalid((flags) => {
      const kept: Record<string, string[]> = {};
      for (const line of stripped) {
        const before = lines.find((l) => l.id === line.id);
        const left = (flags[line.id] ?? []).filter(
          (column) => before && before[column] === line[column],
        );
        if (left.length) kept[line.id] = left;
      }
      return kept;
    });
    onChange(stripped);
  };

  return (
    <LineGrid
      lines={shown}
      onChange={change}
      invalidCells={mergeFlags(invalid, problems)}
      onPasteRows={
        readOnly
          ? undefined
          : (rows, start, cols) => {
              const pasted = pasteRows(rows, start, cols, lines, {
                side,
                date,
                accounts,
                taxCodes,
                locale,
                projects,
              });
              onChange(pasted.lines);
              setInvalid((flags) => ({ ...flags, ...pasted.invalid }));
            }
      }
      columns={visibleColumns}
      newLine={newDocumentLine}
      labels={labels}
      locale={locale}
      currency={currency}
      readOnly={readOnly}
      // The Project column (J-01-T08) is always hidden until the person shows it.
      defaultHiddenColumns={[
        ...(bank ? [] : defaultHiddenColumns),
        ...(projects ? ["project"] : []),
      ]}
      columnStore={columnStore}
      stacked
      onLineRemoved={(_line, index, restore) =>
        toast?.toast({
          title: labels.lineRemoved(index + 1),
          undo: { label: labels.undo, altText: labels.undoAlt, onUndo: restore },
        })
      }
    />
  );
}

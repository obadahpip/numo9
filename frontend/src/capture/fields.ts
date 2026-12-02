/**
 * The review form's fields (E-05-T15, T16): which fields the form shows, in what visual order, and
 * the keyboard order — **lowest confidence first** (Low, then Medium, then High; the lowest score
 * first within a band; a field not found counts as Low with a score of 0).
 */
import type { Band, CaptureField, CaptureItem } from "./api";

/** The form's fields in their visual order (the API's field names). */
export const FORM_FIELDS = [
  "supplier",
  "supplier_name",
  "invoice_number",
  "date",
  "currency",
  "subtotal",
  "gst",
  "hst",
  "qst",
  "pst",
  "tax_total",
  "total",
  "account",
  "tax_code",
] as const;
export type FormField = (typeof FORM_FIELDS)[number];

/** Fields always on the form, even when nothing was read for them. */
const ALWAYS: ReadonlySet<FormField> = new Set([
  "supplier",
  "supplier_name",
  "invoice_number",
  "date",
  "currency",
  "subtotal",
  "tax_total",
  "total",
  "account",
  "tax_code",
]);

export const AMOUNT_FIELDS: ReadonlySet<FormField> = new Set([
  "subtotal",
  "gst",
  "hst",
  "qst",
  "pst",
  "tax_total",
  "total",
]);

const BAND_RANK: Record<Band, number> = { low: 0, medium: 1, high: 2 };

export interface FormRow {
  name: FormField;
  /** Position in the visual layout (CSS order). */
  position: number;
  field: CaptureField | null;
  band: Band;
  score: number;
}

/** The rows of the form for an item: always-present fields plus any tax amount that was read. */
export function formRows(item: Pick<CaptureItem, "fields">): FormRow[] {
  const byName = new Map(item.fields.map((field) => [field.name, field]));
  return FORM_FIELDS.flatMap((name, position) => {
    const field = byName.get(name) ?? null;
    if (!field && !ALWAYS.has(name)) return [];
    const found = Boolean(field?.value);
    return [
      {
        name,
        position,
        field,
        band: found && field ? field.band : "low",
        score: found && field ? Number(field.confidence) : 0,
      },
    ];
  });
}

/** Keyboard (DOM) order: lowest confidence first, then the visual order. */
export function tabOrder(rows: readonly FormRow[]): FormRow[] {
  return [...rows].sort(
    (a, b) => BAND_RANK[a.band] - BAND_RANK[b.band] || a.score - b.score || a.position - b.position,
  );
}

/** The value a field starts with on the form. */
export function initialValue(row: FormRow): string {
  return row.field?.value ?? "";
}

/** An item whose every field is High (the bulk-confirm rule). */
export function allHigh(item: Pick<CaptureItem, "band" | "status">): boolean {
  return item.status === "done" && item.band === "high";
}

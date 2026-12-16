// Y-02-T34: the review of one capture item (E-05) — types of GET /api/v1/o/{org}/capture/items/{id}
// (an untyped object in the OpenAPI document; same shape as the web's src/capture/api.ts) and the
// form logic the screen uses:
//
// - the four fields reviewed on the phone: supplier, date, total, tax — each with the server's
//   confidence band (high / medium / low; a field not read at all counts as low);
// - gap-32: every LOW field must be touched (edited, or "Looks right") before Create bill /
//   Create expense; the server computes the bands, the app never re-scores;
// - the confirm body (`POST …/confirm`): amounts are decimal strings from integer cents.

export type Band = "high" | "medium" | "low";
export type CreateKind = "bill" | "expense";
export type ReviewField = "supplier" | "date" | "total" | "tax";
export const REVIEW_FIELDS: readonly ReviewField[] = ["supplier", "date", "total", "tax"];

/** The E-05 field each review field shows. */
export const SOURCE_FIELD: Record<ReviewField, string> = {
  supplier: "supplier_name",
  date: "date",
  total: "total",
  tax: "tax_total",
};

export interface CaptureField {
  name: string;
  value: string;
  raw_text: string;
  confidence: string;
  band: Band;
  source: string;
  corrected: boolean;
}

export interface BillLink {
  id: string;
  number: string;
  supplier_invoice_no: string;
  date: string;
  total: string;
  status: string;
  url: string;
}

export interface CreatedLink {
  kind: "bill" | "expense" | "asset";
  id: string;
  url: string;
}

export interface CaptureItem {
  id: string;
  document: { id: string; name: string; mime: string; size: number };
  status: "queued" | "running" | "done" | "failed";
  review_status: "pending" | "confirmed" | "dismissed";
  error_code: string;
  error_message: string;
  supplier: { id: string; name: string } | null;
  summary: {
    supplier_name: string;
    date: string;
    total: string;
    currency: string;
    invoice_number: string;
  };
  band: Band;
  created: CreatedLink | null;
  fields: CaptureField[];
  supplier_match: {
    match?: "bn" | "name" | "";
    candidates?: { id: string; name: string; score: number }[];
    suggestion?: { display_name?: string; bn?: string };
  };
  notes: { code: string; message: string }[];
  duplicates: { existing: BillLink | null; suspects: { id: string; message: string }[] };
  document_date: string | null;
}

export interface ConfirmBody {
  kind: CreateKind;
  supplier?: string | null;
  create_supplier?: { display_name: string } | null;
  supplier_name?: string;
  invoice_number?: string;
  date: string;
  currency?: string;
  tax_total?: string | null;
  total: string;
  acknowledge_similar?: boolean;
}

/** Supplier choice: an existing contact, or create one from the name read. */
export type SupplierChoice =
  { kind: "existing"; id: string; name: string } | { kind: "new"; name: string };

export interface ReviewValues {
  supplier: SupplierChoice | null;
  /** YYYY-MM-DD or null. */
  date: string | null;
  /** Integer cents. */
  total: number | null;
  tax: number | null;
}

/** "45.20" → 4520; anything that isn't a plain decimal → null (never floats). */
export function decimalToCents(value: string | null | undefined): number | null {
  const text = (value ?? "").trim().replace(/,/g, "");
  const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(text);
  if (!match) return null;
  const [, sign, whole, fraction = ""] = match;
  const cents = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return sign ? -cents : cents;
}

/** 4520 → "45.20". */
export function centsToDecimalString(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(Math.trunc(cents));
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

function field(item: CaptureItem, name: string): CaptureField | undefined {
  return item.fields.find((f) => f.name === name && f.value !== "");
}

/** The band shown for a review field: the server's, or low when nothing was read. */
export function bandOf(item: CaptureItem, name: ReviewField): Band {
  if (name === "supplier" && item.supplier && item.supplier_match.match === "bn") return "high";
  return field(item, SOURCE_FIELD[name])?.band ?? "low";
}

/** The fields that block submit until touched (gap-32). */
export function lowFields(item: CaptureItem): ReviewField[] {
  return REVIEW_FIELDS.filter((name) => bandOf(item, name) === "low");
}

export function initialValues(item: CaptureItem): ReviewValues {
  const name = field(item, "supplier_name")?.value ?? item.summary.supplier_name ?? "";
  const supplier: SupplierChoice | null = item.supplier
    ? { kind: "existing", id: item.supplier.id, name: item.supplier.name }
    : name
      ? { kind: "new", name }
      : null;
  const date = field(item, "date")?.value ?? item.document_date ?? null;
  return {
    supplier,
    date: date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : null,
    total: decimalToCents(field(item, "total")?.value),
    tax: decimalToCents(field(item, "tax_total")?.value),
  };
}

/** What is missing before a draft can be created (field → reason key), besides gap-32. */
export function missingValues(values: ReviewValues, kind: CreateKind): ReviewField[] {
  const missing: ReviewField[] = [];
  if (kind === "bill" && !values.supplier) missing.push("supplier");
  if (!values.date) missing.push("date");
  if (values.total === null) missing.push("total");
  return missing;
}

export function confirmBody(
  item: CaptureItem,
  values: ReviewValues,
  kind: CreateKind,
  acknowledgeSimilar = false,
): ConfirmBody {
  const supplier = values.supplier;
  const body: ConfirmBody = {
    kind,
    date: values.date ?? "",
    total: centsToDecimalString(values.total ?? 0),
    tax_total: values.tax === null ? null : centsToDecimalString(values.tax),
    invoice_number: field(item, "invoice_number")?.value ?? "",
    currency: item.summary.currency || "",
    supplier_name: supplier?.name ?? "",
    acknowledge_similar: acknowledgeSimilar,
  };
  if (supplier?.kind === "existing") body.supplier = supplier.id;
  else if (supplier?.kind === "new" && kind === "bill") {
    body.create_supplier = { display_name: supplier.name };
  }
  return body;
}

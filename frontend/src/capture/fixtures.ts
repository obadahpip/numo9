/** Capture fixtures (E-05) for component tests and Playwright mocks, in the API's shape
 * (backend/numo9/capture/api.py, checked by backend/tests/test_capture_api.py). */
import type { Band, CaptureField, CaptureItem, CaptureItemRow, CaptureList } from "./api";

export const ORG = "2b7d4e10-6c1a-4f8e-9d2b-5a1c3e7f9b20";
export const SUPPLIER = "5c0f8a21-3b4d-4e6f-8a9b-0c1d2e3f4a5b";
export const ACCOUNT = "6d1e9b32-4c5e-4f70-9bac-1d2e3f4a5b6c";
export const TAX_CODE = "7e2fac43-5d6f-4081-acbd-2e3f4a5b6c7d";

export function itemId(n: number): string {
  return `a0000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
}

function field(
  name: string,
  value: string,
  confidence: string,
  bbox: CaptureField["bbox"],
  raw = "",
): CaptureField {
  const score = Number(confidence);
  const band: Band = score >= 0.9 ? "high" : score >= 0.6 ? "medium" : "low";
  return { name, value, raw_text: raw, confidence, band, bbox, source: "ocr", corrected: false };
}

const box = (page: number, y: number) => ({ page, x0: 0.1, y0: y, x1: 0.9, y1: y + 0.03 });

/** The Staples receipt of the wireframes: invoice number Low, tax Medium, the rest High. */
export function captureFields(overrides: Record<string, string> = {}): CaptureField[] {
  const confidence = (name: string, fallback: string) => overrides[name] ?? fallback;
  return [
    field(
      "supplier",
      SUPPLIER,
      confidence("supplier", "0.990"),
      box(1, 0.05),
      "Staples Canada ULC",
    ),
    field(
      "supplier_name",
      "Staples Canada ULC",
      confidence("supplier_name", "0.990"),
      box(1, 0.05),
    ),
    field("invoice_number", "48Z1", confidence("invoice_number", "0.410"), box(1, 0.22)),
    field("date", "2026-11-14", confidence("date", "0.950"), box(1, 0.26)),
    field("currency", "CAD", confidence("currency", "0.900"), null),
    field("subtotal", "50.00", confidence("subtotal", "0.950"), box(1, 0.5)),
    field("hst", "6.50", confidence("hst", "0.740"), box(1, 0.55)),
    field("tax_total", "6.50", confidence("tax_total", "0.950"), box(1, 0.55)),
    field("total", "56.50", confidence("total", "0.970"), box(2, 0.1)),
    field("account", ACCOUNT, confidence("account", "0.800"), null, "6100 · Office supplies"),
    field(
      "tax_code",
      TAX_CODE,
      confidence("tax_code", "0.970"),
      box(1, 0.55),
      "HST 13 % (Ontario) on purchases",
    ),
  ];
}

export function captureRow(n: number, fields: Partial<CaptureItemRow> = {}): CaptureItemRow {
  return {
    id: itemId(n),
    document: {
      id: `d0000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
      name: `receipt-${String(n).padStart(2, "0")}.pdf`,
      mime: "application/pdf",
      size: 24_000,
      source: "email",
      preview_status: "ready",
      period: "2026-11",
      tax_year: 2026,
    },
    status: "done",
    status_label: "Read",
    review_status: "pending",
    provider: "onserver",
    error_code: "",
    error_message: "",
    supplier: { id: SUPPLIER, name: "Staples Canada ULC" },
    summary: {
      supplier_name: "Staples Canada ULC",
      date: "2026-11-14",
      total: "56.50",
      currency: "CAD",
      invoice_number: `48${n}`,
    },
    min_confidence: "0.950",
    band: "high",
    counts: { high: 11, medium: 0, low: 0 },
    all_high: true,
    created: null,
    created_at: "2026-11-14T15:00:00Z",
    ...fields,
  };
}

export function captureItem(
  n = 1,
  fields: Partial<CaptureItem> = {},
  confidences: Record<string, string> = {},
): CaptureItem {
  const capture = captureFields(confidences);
  const low = capture.filter((f) => f.band === "low").length;
  const medium = capture.filter((f) => f.band === "medium").length;
  return {
    ...captureRow(n, {
      min_confidence: "0.410",
      band: low ? "low" : medium ? "medium" : "high",
      counts: { high: capture.length - low - medium, medium, low },
      all_high: false,
    }),
    fields: capture,
    pages: [
      { number: 1, width: 612, height: 792 },
      { number: 2, width: 612, height: 792 },
    ],
    checks: { totals: "ok" },
    supplier_match: {
      match: "bn",
      contact: SUPPLIER,
      contact_name: "Staples Canada ULC",
      candidates: [],
      suggestion: {},
    },
    tax: { code: "purchase.ON.standard", name: "HST 13 % (Ontario) on purchases", check: "ok" },
    language: "en",
    notes: [],
    lines: [],
    duplicates: { existing: null, suspects: [] },
    document_date: "2026-11-14",
    duration_ms: 812,
    attempts: 1,
    queue: { position: 1, total: 3, previous: null, next: itemId(n + 1) },
    ...fields,
  };
}

export function captureList(
  results: CaptureItemRow[],
  fields: Partial<CaptureList> = {},
): CaptureList {
  return {
    tab: "review",
    counts: { review: results.length, failed: 0, reading: 0, confirmed: 0, dismissed: 0 },
    results,
    ...fields,
  };
}

/** A white 1×1 PNG: the page image of the viewer in tests. */
export const PAGE_PNG = Uint8Array.from(
  atob(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=",
  ),
  (c) => c.charCodeAt(0),
);

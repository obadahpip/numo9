import type { DocRequestDetail, RequestItem, Template, UploadRow } from "./api";

export const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
export const ORG = "0a1b2c3d-1111-4222-8333-444455556666";
export const REQUEST = "7e57a1b2-0000-4000-8000-000000000001";

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export const TEMPLATES: Template[] = [
  {
    id: "t-gst",
    name: "GST/HST quarter",
    description: "Documents for the quarter's GST/HST return.",
    seed_key: "gst_hst_quarter",
    items: [
      {
        label: "Bank and credit card statements for the quarter",
        label_fr: "Relevés bancaires et de carte de crédit du trimestre",
        description: "",
        required: true,
        due_offset_days: 5,
      },
      {
        label: "Sales invoices or a sales summary for the quarter",
        label_fr: "Factures de vente ou sommaire des ventes du trimestre",
        description: "",
        required: true,
        due_offset_days: null,
      },
      {
        label: "Notes on unusual sales or purchases (exports, exempt sales)",
        label_fr: "Notes sur les ventes ou achats inhabituels (exportations, ventes exonérées)",
        description: "",
        required: false,
        due_offset_days: null,
      },
    ],
  },
];

export const ORGANISATIONS = [
  { id: ORG, name: "Maple & Pine Supply Co.", has_owner: true },
  { id: "e7ab1e00-1111-4222-8333-444455556666", name: "Érable Bakery Inc.", has_owner: false },
];

export function upload(overrides: Partial<UploadRow> = {}): UploadRow {
  return {
    id: "u1",
    version: 1,
    current: true,
    duplicate: false,
    uploaded_at: "2026-12-08T15:00:00Z",
    uploaded_by: { id: "ana", name: "Ana Owner" },
    document: {
      id: "d1",
      name: "t4-2026.pdf",
      size: 52_000,
      mime: "application/pdf",
      status: "clean",
    },
    ...overrides,
  };
}

export function item(overrides: Partial<RequestItem> = {}): RequestItem {
  return {
    id: "i1",
    position: 1,
    label: "T4 slips",
    label_en: "T4 slips",
    label_fr: "Feuillets T4",
    description: "",
    required: true,
    due_date: "2027-02-15",
    status: "pending",
    status_label: "Pending",
    na_reason: "",
    review_comment: "",
    reviewed_by: null,
    reviewed_at: null,
    uploads: [],
    ...overrides,
  };
}

export function detail(overrides: Partial<DocRequestDetail> = {}): DocRequestDetail {
  return {
    id: REQUEST,
    number: "REQ-0001",
    title: "Year-end 2026 documents",
    message: "",
    status: "sent",
    status_label: "Sent",
    practice: { id: PRACTICE, name: "Lakeview CPA" },
    organisation: { id: ORG, name: "Maple & Pine Supply Co." },
    tax_year: 2026,
    period: "2026-12",
    due_date: "2027-02-15",
    sent_at: "2026-12-07T14:00:00Z",
    completed_at: null,
    cancelled_reason: "",
    progress: {
      total: 3,
      required: 2,
      done: 0,
      required_done: 0,
      percent: 0,
      pending: 2,
      uploaded: 1,
      accepted: 0,
      rejected: 0,
      na: 0,
    },
    items: [
      item(),
      item({
        id: "i2",
        position: 2,
        label: "December bank statements",
        label_en: "December bank statements",
        label_fr: "Relevés bancaires de décembre",
        status: "uploaded",
        status_label: "Uploaded",
        uploads: [
          upload({
            id: "u3",
            version: 2,
            document: { ...upload().document, id: "d3", name: "td-dec.pdf" },
          }),
          upload({
            id: "u2",
            version: 1,
            current: false,
            document: { ...upload().document, id: "d2", name: "td-dec-old.pdf" },
          }),
        ],
      }),
      item({
        id: "i3",
        position: 3,
        label: "Asset invoices",
        label_en: "Asset invoices",
        label_fr: "Factures d’actifs",
        required: false,
        due_date: null,
      }),
    ],
    engagement: null,
    template: null,
    sent_by: { id: "sam", name: "Sam Patel" },
    owners: [{ id: "ana", name: "Ana Owner" }],
    ...overrides,
  };
}

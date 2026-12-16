// Y-02-T24…T27: the Approvals data layer — every call is a real backend endpoint (manifest:
// src/api/endpoints.manifest.json):
//
//   GET  /api/v1/mobile/approvals                     the tab: bills + expense claims, each with
//                                                     can_approve / blocked / limit (mobile_home)
//   GET  /api/v1/mobile/approvals/bills/{id}          one bill's approval row + history
//   GET  /api/v1/o/{org}/bills/{id}                   lines, tax, PO (E-02)
//   GET  /api/v1/o/{org}/bills/{id}/preview           duplicates, PO/GRN match panel, ITC, routing
//   GET  /api/v1/o/{org}/files/attachments            the bill's documents (A-06)
//   GET  /api/v1/o/{org}/files/{id}/url               a 5-minute signed URL (image / PDF)
//   POST /api/v1/o/{org}/bills/{id}/approve|reject    the decision (server = authority, A-03)
//   GET  /api/v1/o/{org}/expense-claims/{id}          a claim with receipts, can_approve (E-04)
//   POST /api/v1/o/{org}/expense-claims/{id}/approve|reject
//
// The server computes totals, tax, limits and who may approve; the app only shows them.
import { useQuery } from "@tanstack/react-query";

import { unwrap, type ApiClient, type Schema } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type BillApprovalRow = Schema<"MobileBillApprovalRow">;
export type ClaimApprovalRow = Schema<"MobileClaimApprovalRow">;
export type BillBlocked = NonNullable<BillApprovalRow["blocked"]>;
export type ClaimBlocked = NonNullable<ClaimApprovalRow["blocked"]>;
export type MatchStatus = BillApprovalRow["match"];
export type BillHistoryEvent = Schema<"MobileBillHistoryEvent">;
export type Attachment = Schema<"Attachment">;

type SectionState = "ok" | "gated" | "forbidden" | "error";

/** One list of the tab (`gated` / `forbidden` / `error` only in those states). */
export interface ApprovalSection<Row> {
  state: SectionState;
  limit: string | null;
  count: number;
  results: Row[];
  gated?: Schema<"MobileGate"> | null;
  forbidden?: Schema<"MobileForbidden"> | null;
  error?: Schema<"MobileSectionError"> | null;
}

export interface ApprovalsBody {
  as_of: string;
  bills?: ApprovalSection<BillApprovalRow>;
  expense_claims?: ApprovalSection<ClaimApprovalRow>;
}

export interface BillApprovalBody {
  id: string;
  approval: BillApprovalRow | null;
  history: BillHistoryEvent[];
}

// ---- bodies the OpenAPI document types as plain objects (backend dicts: purchases/api.py,
// purchases/expense_api.py); only the fields the screens read ----------------------------------

export type BillStatus =
  "draft" | "awaiting_approval" | "awaiting_payment" | "partially_paid" | "paid" | "void";

export interface BillLine {
  id: string;
  description: string;
  quantity: string;
  unit_price: string;
  account: { id: string; code: string; name: string } | null;
  tax_code: { id: string; code: string } | null;
  po_line: string | null;
  net: string;
  tax_amount: string;
  amount: string;
}

export interface BillDetail {
  id: string;
  number: string;
  status: BillStatus;
  status_label: string;
  supplier: { id: string; name: string };
  supplier_invoice_no: string;
  reference: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_due: string;
  currency: string;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  holdback_amount: string;
  version: number;
  purchase_order: { id: string; number: string } | null;
  submitted_at: string | null;
  approved_at: string | null;
  approved_by: string;
  lines: BillLine[];
}

export interface MatchRow {
  line: string;
  po: string;
  description: string;
  ordered: string;
  received: string;
  quantity: string;
  po_price: string;
  price: string;
  status: "green" | "amber" | "red";
  received_later?: boolean;
}

export interface DuplicateSuspect {
  id: string;
  number: string;
  supplier_invoice_no: string;
  date: string;
  total: string;
  message: string;
}

export interface BillPreview {
  duplicates: DuplicateSuspect[];
  match: MatchRow[];
  routing: { explanation: string };
  itc: { tax: string; claimable: string; cost: string }[];
}

export type ClaimStatus = "draft" | "submitted" | "approved" | "rejected" | "reimbursed" | string;

export interface ClaimLine {
  id: string;
  kind: "receipt" | "mileage";
  date: string;
  description: string;
  merchant?: string;
  account: { id: string; code: string; name: string } | null;
  amount: string;
  receipt?: { id: string; name: string } | null;
  from_place?: string;
  to_place?: string;
  distance_km?: string;
}

export interface ClaimDetail {
  id: string;
  number: string;
  title: string;
  status: ClaimStatus;
  status_label: string;
  claimant: { id: string; name: string } | null;
  submitted_at: string | null;
  currency: string;
  total: string;
  submitted_by: { id: string; name: string } | null;
  decided_by: { id: string; name: string } | null;
  decided_at: string | null;
  rejection_reason: string;
  notes: string;
  lines: ClaimLine[];
  can_approve: boolean;
  /** E-04 `_blocked`: status, self, permission, limit — null when the person may approve. */
  blocked: "status" | "self" | "permission" | "limit" | null;
}

/** A body the OpenAPI document leaves untyped, read as the backend's dict above. */
function as<T>(body: unknown): T {
  return body as T;
}

// ---- keys --------------------------------------------------------------------------------------

export const approvalsKey = (orgId: string) => orgKey(orgId, "approvals", "list");
export const billKey = (orgId: string, id: string) => orgKey(orgId, "approvals", "bill", id);
export const billApprovalKey = (orgId: string, id: string) =>
  orgKey(orgId, "approvals", "bill", id, "approval");
export const billPreviewKey = (orgId: string, id: string) =>
  orgKey(orgId, "approvals", "bill", id, "preview");
export const billAttachmentsKey = (orgId: string, id: string) =>
  orgKey(orgId, "approvals", "bill", id, "attachments");
export const claimKey = (orgId: string, id: string) => orgKey(orgId, "approvals", "claim", id);
const none = (...parts: string[]) => userKey("approvals", "none", ...parts);

// ---- reads -------------------------------------------------------------------------------------

export function fetchApprovals(api: ApiClient, orgId: string): Promise<ApprovalsBody> {
  return unwrap(
    api.GET("/api/v1/mobile/approvals", { params: { header: { "X-Numo9-Org": orgId } } }),
  ).then((body) => as<ApprovalsBody>(body));
}

export function useApprovals(orgId: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? approvalsKey(orgId) : none("list"),
    queryFn: () => fetchApprovals(api, orgId as string),
    enabled: !!orgId,
    staleTime: STALE_TIMES.live,
  });
}

export function useBillApproval(orgId: string | null, id: string) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? billApprovalKey(orgId, id) : none("approval", id),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/mobile/approvals/bills/{public_id}", {
          params: { path: { public_id: id }, header: { "X-Numo9-Org": orgId as string } },
        }),
      ).then((body) => as<BillApprovalBody>(body)),
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

export function useBill(orgId: string | null, id: string) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? billKey(orgId, id) : none("bill", id),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/bills/{public_id}", {
          params: { path: { org: orgId as string, public_id: id } },
        }),
      ).then((body) => as<BillDetail>(body)),
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

export function useBillPreview(orgId: string | null, id: string) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? billPreviewKey(orgId, id) : none("preview", id),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/bills/{public_id}/preview", {
          params: { path: { org: orgId as string, public_id: id } },
        }),
      ).then((body) => as<BillPreview>(body)),
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

/** The record type of bills in the attachments API (A-06: `<app>.<Model>`). */
export const BILL_RECORD_TYPE = "purchases.Bill";

export function useBillAttachments(orgId: string | null, id: string) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? billAttachmentsKey(orgId, id) : none("attachments", id),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/files/attachments", {
          params: {
            path: { org: orgId as string },
            query: { record_type: BILL_RECORD_TYPE, record_id: id },
          },
        }),
      ).then((body) => body.results),
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

/** A fresh 5-minute signed URL of a document (never cached: it expires). */
export function signedUrl(
  api: ApiClient,
  orgId: string,
  documentId: string,
  download = false,
): Promise<string> {
  return unwrap(
    api.GET("/api/v1/o/{org}/files/{public_id}/url", {
      params: {
        path: { org: orgId, public_id: documentId },
        query: { variant: "file", download },
      },
    }),
  ).then((body) => body.url);
}

export function useClaim(orgId: string | null, id: string) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? claimKey(orgId, id) : none("claim", id),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/o/{org}/expense-claims/{public_id}", {
          params: { path: { org: orgId as string, public_id: id } },
        }),
      ).then((body) => as<ClaimDetail>(body)),
    enabled: !!orgId && !!id,
    staleTime: STALE_TIMES.detail,
  });
}

// ---- decisions (online-only; never queued) -----------------------------------------------------

export type DecisionKind = "bill" | "claim";
/** The package feature each decision needs (useWriteGuard, Y-02-T45). */
export const APPROVE_FEATURE: Record<DecisionKind, string> = {
  bill: "accounting.bills.approve",
  claim: "accounting.expense_claims.approve",
};
export type Decision =
  { action: "approve"; withVariance?: boolean } | { action: "reject"; reason: string };

export async function decide(
  api: ApiClient,
  orgId: string,
  kind: DecisionKind,
  id: string,
  decision: Decision,
): Promise<void> {
  const path = { org: orgId, public_id: id };
  if (kind === "bill") {
    if (decision.action === "approve") {
      await unwrap(
        api.POST("/api/v1/o/{org}/bills/{public_id}/approve", {
          params: { path },
          body: decision.withVariance ? { with_variance: true } : {},
        }),
      );
    } else {
      await unwrap(
        api.POST("/api/v1/o/{org}/bills/{public_id}/reject", {
          params: { path },
          body: { reason: decision.reason },
        }),
      );
    }
    return;
  }
  if (decision.action === "approve") {
    await unwrap(
      api.POST("/api/v1/o/{org}/expense-claims/{public_id}/approve", { params: { path } }),
    );
  } else {
    await unwrap(
      api.POST("/api/v1/o/{org}/expense-claims/{public_id}/reject", {
        params: { path },
        body: { reason: decision.reason },
      }),
    );
  }
}

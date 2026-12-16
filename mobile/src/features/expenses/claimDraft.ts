// Y-03-T15: a claim draft goes through the send queue ("expense-draft", ADR-0024): if the
// connection drops while saving, the draft — with its receipt photos, kept in the app's documents
// folder — stays on the phone and is sent once the connection is back. The job first uploads the
// photos not uploaded yet (your own documents, POST /api/v1/o/{org}/me/uploads), then creates the
// claim (POST …/me/employee/claims — the server makes ONE claim per Idempotency-Key, the same key
// on every retry) or saves your existing draft / rejected claim (PATCH, idempotent by nature).
import type { ApiClient } from "@/api";
import { uploadAttachment } from "@/features/requests/attachments";
import { JobFailure, registerJobHandler, type JsonObject } from "@/queue";
import { appApiClient } from "@/shell/api";

import { saveClaim, type ClaimInput } from "./api";
import type { ReceiptPhoto } from "./ReceiptPhotoField";
import { sendJob, type JobOutcome } from "./sendJob";

export const EXPENSE_DRAFT = "expense-draft" as const;

/** A receipt photo of line `line` still to upload before the claim is sent. */
export interface PendingReceipt {
  line: number;
  uri: string;
  name: string;
  size: number;
  mimeType: string;
}

export interface ExpenseDraftPayload {
  /** Your existing claim (draft / rejected), or null for a new one. */
  claimId: string | null;
  claim: ClaimInput;
  receipts: PendingReceipt[];
}

let client: () => ApiClient = appApiClient;

/** The client the job handler sends with (the screen's own client: tests, previews). */
export function setExpenseDraftClient(next: () => ApiClient): void {
  client = next;
}

/** Upload the photos not on the server yet; the claim input with their document ids. */
export async function withUploadedReceipts(
  api: ApiClient,
  orgId: string,
  claim: ClaimInput,
  receipts: readonly PendingReceipt[],
): Promise<ClaimInput> {
  const lines = claim.lines.map((line) => ({ ...line }));
  for (const receipt of receipts) {
    const line = lines[receipt.line];
    if (!line || line.receipt) continue;
    if (!receipt.uri) throw new JobFailure("receipt file missing", { retryable: false });
    const uploaded = await uploadAttachment(api, orgId, {
      uri: receipt.uri,
      name: receipt.name,
      size: receipt.size,
      mimeType: receipt.mimeType,
    });
    line.receipt = uploaded.id;
  }
  return { ...claim, lines };
}

registerJobHandler(EXPENSE_DRAFT, async ({ payload, orgId, headers }) => {
  const draft = payload as unknown as ExpenseDraftPayload;
  const api = client();
  const claim = await withUploadedReceipts(api, orgId, draft.claim, draft.receipts ?? []);
  const saved = await saveClaim(api, orgId, draft.claimId, claim, headers);
  return { id: saved.id };
});

/** The pending uploads of a form's lines (photos with a local file and no document id yet). */
export function pendingReceipts(photos: readonly (ReceiptPhoto | null)[]): PendingReceipt[] {
  const found: PendingReceipt[] = [];
  photos.forEach((photo, line) => {
    if (photo && !photo.id && photo.uri) {
      found.push({
        line,
        uri: photo.uri,
        name: photo.name,
        size: photo.size,
        mimeType: photo.mimeType,
      });
    }
  });
  return found;
}

/** Save the draft through the queue and wait for its first answer. */
export function sendExpenseDraft(
  orgId: string,
  draft: ExpenseDraftPayload,
  description: string,
): Promise<JobOutcome> {
  return sendJob(EXPENSE_DRAFT, orgId, draft as unknown as JsonObject, description);
}

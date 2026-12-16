// Y-02-T16: a new invoice draft goes through the send queue ("invoice-draft", ADR-0024): if the
// connection drops while saving, the draft is kept on the phone and saved once the connection is
// back — with the SAME Idempotency-Key on every attempt, so the server never makes it twice
// (POST /api/v1/o/{org}/invoices answers the first 201 again for a known key, Y-02-T16 backend).
// A refusal (a field the server rejects) comes back to the form with the server's message.
import { ValidationError, type ApiClient } from "@/api";
import { isOnline } from "@/net";
import {
  getSendQueue,
  registerJobHandler,
  type JobError,
  type JsonObject,
  type QueueJob,
  type SendQueue,
} from "@/queue";
import { appApiClient } from "@/shell/api";

import { createInvoice, type InvoiceBody } from "./editorApi";

export const INVOICE_DRAFT = "invoice-draft" as const;

let client: () => ApiClient = appApiClient;

/** The client the job handler sends with (the screen's own client: tests, previews). */
export function setInvoiceDraftClient(next: () => ApiClient): void {
  client = next;
}

// The payload is the InvoiceRequest body itself (JSON), persisted as the queue's job payload.
registerJobHandler(INVOICE_DRAFT, async ({ payload, orgId, headers }) => {
  try {
    const made = await createInvoice(client(), orgId, payload as unknown as InvoiceBody, headers);
    return { id: made.id };
  } catch (error) {
    throw readable(error);
  }
});

/** A refused body's field messages ("The due date is before the invoice date.") as the job's
 * message — the form shows it (DRF field errors carry no `detail`). */
function readable(error: unknown): unknown {
  if (!(error instanceof ValidationError)) return error;
  const parts = [...error.formErrors, ...Object.values(error.fieldErrors).flat()];
  if (!parts.length) return error;
  const fields = Object.fromEntries(
    Object.entries(error.fieldErrors).map(([key, messages]) => [key, [...messages]]),
  );
  return new ValidationError(
    {
      status: error.status,
      code: error.code,
      message: parts.join(" "),
      reference: error.reference,
      body: error.body,
    },
    fields,
    [...error.formErrors],
  );
}

export type DraftOutcome =
  | { kind: "saved"; id: string | null }
  /** Kept on the phone: no connection (or the server is unreachable); saved later. */
  | { kind: "waiting"; jobId: string }
  /** Refused by the server: the draft goes back to the form (the job is removed). */
  | { kind: "refused"; error: JobError };

function outcomeOf(job: QueueJob | undefined): DraftOutcome | null {
  if (!job) return null;
  if (job.status === "done") {
    const result = job.result as { id?: string } | null;
    return { kind: "saved", id: result?.id ?? null };
  }
  if (job.status === "failed" && job.lastError) {
    const status = job.lastError.status ?? 0;
    if (status >= 400 && status < 500 && status !== 401 && status !== 408 && status !== 429) {
      return { kind: "refused", error: job.lastError };
    }
    return { kind: "waiting", jobId: job.id };
  }
  if (job.status === "pending" && (job.attempts > 0 || job.lastError)) {
    return { kind: "waiting", jobId: job.id };
  }
  return null;
}

/**
 * Queue the draft and wait for the first answer: saved, kept for later (no connection) or
 * refused (then the job is removed: the form keeps the draft and shows why).
 */
export async function saveInvoiceDraft(
  orgId: string,
  body: InvoiceBody,
  description: string,
  { queue = getSendQueue(), timeoutMs = 20_000 }: { queue?: SendQueue; timeoutMs?: number } = {},
): Promise<DraftOutcome> {
  const job = await queue.enqueue({
    type: INVOICE_DRAFT,
    orgId,
    payload: body as unknown as JsonObject,
    description,
  });
  if (!isOnline()) return { kind: "waiting", jobId: job.id };
  const outcome = await new Promise<DraftOutcome>((resolve) => {
    const find = () => queue.getJobs().find((item) => item.id === job.id);
    let unsubscribe: () => void = () => undefined;
    const timer = setTimeout(() => {
      unsubscribe();
      resolve(outcomeOf(find()) ?? { kind: "waiting", jobId: job.id });
    }, timeoutMs);
    const check = () => {
      const found = outcomeOf(find());
      if (!found) return;
      clearTimeout(timer);
      unsubscribe();
      resolve(found);
    };
    unsubscribe = queue.subscribe(check);
    check();
  });
  if (outcome.kind === "refused") await queue.remove(job.id);
  return outcome;
}

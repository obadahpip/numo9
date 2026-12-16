// Y-03-T12: a leave request goes through the send queue ("leave-draft", ADR-0024): if the
// connection drops while sending, the request is kept on the phone and sent once the connection
// is back — with the SAME Idempotency-Key on every attempt, so the server never makes it twice
// (POST /api/v1/me/employee/leave/requests answers the first request again for a known key).
// A refusal (overlap, balance…) comes back to the form with the server's message.
import type { ApiClient } from "@/api";
import { isOnline } from "@/net";
import {
  getSendQueue,
  registerJobHandler,
  type JobError,
  type QueueJob,
  type SendQueue,
} from "@/queue";
import { appApiClient } from "@/shell/api";

import { createLeaveRequest, type LeaveInput } from "./leaveApi";

export type LeaveDraftPayload = {
  policy: string;
  start_date: string;
  end_date: string;
  starts_afternoon: boolean;
  ends_morning: boolean;
  note: string;
  attachments: string[];
};

// Not declared in JobPayloads (module augmentation is program-wide and the queue's own tests
// enqueue "leave-draft" jobs with other payloads): the handler reads the JSON payload as this.

export const LEAVE_DRAFT = "leave-draft" as const;

let client: () => ApiClient = appApiClient;

/** The client the job handler sends with (the screen's own client: tests, previews). */
export function setLeaveDraftClient(next: () => ApiClient): void {
  client = next;
}

registerJobHandler(LEAVE_DRAFT, async ({ payload, orgId, headers }) => {
  const input = payload as unknown as LeaveDraftPayload;
  const made = await createLeaveRequest(client(), orgId, input, headers);
  return { id: made.id };
});

export type SendOutcome =
  | { kind: "sent"; id: string | null }
  /** Kept on the phone: no connection (or the server is unreachable); sent later. */
  | { kind: "waiting"; jobId: string }
  /** Refused by the server: the draft goes back to the form (the job is removed). */
  | { kind: "refused"; error: JobError };

function outcomeOf(job: QueueJob | undefined): SendOutcome | null {
  if (!job) return null;
  if (job.status === "done") {
    const result = job.result as { id?: string } | null;
    return { kind: "sent", id: result?.id ?? null };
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
 * Queue the request and wait for the first answer: sent, kept for later (no connection) or
 * refused (then the job is removed: the form keeps the draft and shows why).
 */
export async function sendLeaveRequest(
  orgId: string,
  input: LeaveInput,
  description: string,
  { queue = getSendQueue(), timeoutMs = 20_000 }: { queue?: SendQueue; timeoutMs?: number } = {},
): Promise<SendOutcome> {
  const job = await queue.enqueue({
    type: LEAVE_DRAFT,
    orgId,
    payload: {
      policy: input.policy,
      start_date: input.start_date,
      end_date: input.end_date,
      starts_afternoon: input.starts_afternoon,
      ends_morning: input.ends_morning,
      note: input.note,
      attachments: input.attachments ?? [],
    },
    description,
  });
  if (!isOnline()) return { kind: "waiting", jobId: job.id };
  const outcome = await new Promise<SendOutcome>((resolve) => {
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

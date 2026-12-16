// Y-03-T15 / T21: send one write through the send queue and wait for its first answer — the same
// contract as the leave drafts (requests/leaveDraft.ts): sent (with the handler's result), kept
// on the phone (no connection / server unreachable: the queue sends it later with the SAME
// Idempotency-Key) or refused (a definitive 4xx: the job is removed and the screen shows why).
import { isOnline } from "@/net";
import {
  getSendQueue,
  type JobError,
  type JobType,
  type JsonObject,
  type JsonValue,
  type QueueJob,
  type SendQueue,
} from "@/queue";

export type JobOutcome =
  | { kind: "sent"; result: JsonValue | null }
  /** Kept on the phone: sent once the connection is back. */
  | { kind: "waiting"; jobId: string }
  /** Refused by the server: the job is removed, the draft stays in the form. */
  | { kind: "refused"; error: JobError };

export function jobOutcome(job: QueueJob | undefined): JobOutcome | null {
  if (!job) return null;
  if (job.status === "done") return { kind: "sent", result: job.result ?? null };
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

export interface SendJobOptions {
  queue?: SendQueue;
  timeoutMs?: number;
}

/** Queue the write, then wait (≤ timeoutMs) for sent / waiting / refused. */
export async function sendJob(
  type: JobType,
  orgId: string,
  payload: JsonObject,
  description: string,
  { queue = getSendQueue(), timeoutMs = 20_000 }: SendJobOptions = {},
): Promise<JobOutcome> {
  const job = await queue.enqueue({ type, orgId, payload, description });
  if (!isOnline()) return { kind: "waiting", jobId: job.id };
  const outcome = await new Promise<JobOutcome>((resolve) => {
    const find = () => queue.getJobs().find((item) => item.id === job.id);
    let unsubscribe: () => void = () => undefined;
    const timer = setTimeout(() => {
      unsubscribe();
      resolve(jobOutcome(find()) ?? { kind: "waiting", jobId: job.id });
    }, timeoutMs);
    const check = () => {
      const found = jobOutcome(find());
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

/** The id a handler returned (`{ id }`), if any. */
export function resultId(result: JsonValue | null): string | null {
  if (result && typeof result === "object" && !Array.isArray(result)) {
    const id = (result as { id?: unknown }).id;
    return typeof id === "string" ? id : null;
  }
  return null;
}

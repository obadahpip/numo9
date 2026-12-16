// Y-01-T23: the send queue's types (ADR-0024 — durability while sending, NOT offline mode).

/** The job types of Phase 7 (the queue screen has a label for each). */
export const JOB_TYPES = [
  "capture-upload",
  "expense-draft",
  "leave-draft",
  "timesheet-entry",
  "invoice-draft",
] as const;

export type KnownJobType = (typeof JOB_TYPES)[number];

/**
 * Payload type per job type. Feature modules declare theirs by module augmentation:
 *
 *   declare module "@/queue/types" {
 *     interface JobPayloads { "expense-draft": ExpenseDraftPayload }
 *   }
 *
 * A job type without a declaration takes any JSON object. Payloads are persisted as JSON.
 */
// eslint-disable-next-line @typescript-eslint/no-empty-object-type -- filled by augmentation
export interface JobPayloads {}

export type JobType = KnownJobType | Extract<keyof JobPayloads, string>;

export type JsonValue =
  string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };
export type JsonObject = { [key: string]: JsonValue };

export type PayloadOf<T extends JobType> = T extends keyof JobPayloads
  ? JobPayloads[T]
  : JsonObject;

/**
 * pending — waiting for its (next) attempt; `lastError` set after a failed attempt.
 * sending — an attempt is in flight (reset to pending if the app is killed meanwhile).
 * failed  — the server refused it (definitive 4xx) or it failed too many times; `lastError`
 *           says why; it waits for the user (retry or delete).
 * done    — sent (2xx); kept a short while so the queue screen can show "Sent".
 */
export type JobStatus = "pending" | "sending" | "failed" | "done";

export interface JobError {
  /** The server's message (already in the user's language), or null (no response / unknown). */
  message: string | null;
  /** HTTP status (0: no response). */
  status: number | null;
  /** The backend's stable error code. */
  code: string | null;
  /** Support reference (X-Request-ID). */
  reference: string | null;
}

export interface QueueJob<T extends JobType = JobType> {
  id: string;
  type: T;
  /** Organisation the write belongs to (purged with it). */
  orgId: string;
  payload: PayloadOf<T>;
  /** Created once at enqueue and sent on EVERY attempt (`Idempotency-Key`). */
  idempotencyKey: string;
  /** What the user recognises in the queue screen (file name, "Week of Dec 14"…). */
  description: string | null;
  status: JobStatus;
  /** Attempts made since enqueue or the last manual retry. */
  attempts: number;
  /** Epoch ms of the next automatic attempt (pending jobs). */
  nextAttemptAt: number;
  lastError: JobError | null;
  createdAt: number;
  updatedAt: number;
  /** The handler's result on success (JSON), e.g. the created record's id. */
  result: JsonValue | null;
}

export interface JobContext<T extends JobType = JobType> {
  job: QueueJob<T>;
  payload: PayloadOf<T>;
  orgId: string;
  idempotencyKey: string;
  /** `{ "Idempotency-Key": key }` — pass as the request's headers. */
  headers: Record<string, string>;
}

/**
 * Sends one job. Resolve (optionally with a JSON result) on 2xx; throw the API error otherwise
 * (`unwrap()` does): RetryableError / RateLimitedError / UnauthenticatedError → retried with
 * backoff; any other ApiError → failed with its message; JobFailure lets a handler decide.
 */
export type JobHandler<T extends JobType = JobType> = (
  context: JobContext<T>,
) => Promise<JsonValue | void>;

/** Throw from a handler to say whether trying again can help (e.g. the photo file is gone). */
export class JobFailure extends Error {
  readonly retryable: boolean;
  constructor(message: string, { retryable }: { retryable: boolean }) {
    super(message);
    this.name = "JobFailure";
    this.retryable = retryable;
  }
}

export interface EnqueueInput<T extends JobType> {
  type: T;
  orgId: string;
  payload: PayloadOf<T>;
  description?: string;
}

export interface QueueCounts {
  pending: number;
  sending: number;
  failed: number;
  done: number;
  /** Not yet sent: pending + sending + failed (the offline screen's "items waiting to send"). */
  waiting: number;
}

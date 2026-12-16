// Y-01-T23: the persistent send queue (ADR-0024).
//
// - Every job is written to the encrypted MMKV instance BEFORE its first attempt, so a job
//   survives a dropped connection and an app kill.
// - Its idempotency key is created once at enqueue and sent on every attempt: a retry after a
//   lost response gets the server's stored result, never a second record.
// - Attempts run one at a time, oldest first; only while online. A failed attempt that may
//   succeed later (network, 5xx, 429, 401) is retried with exponential backoff + jitter; a
//   definitive refusal (other 4xx) marks the job failed with the server's reason.
// - flush() runs on enqueue, on reconnect (backoff reset), on app start / foreground, from the
//   background task, and on the timer of the next due retry.
import * as Crypto from "expo-crypto";

import { ApiError, RateLimitedError, RetryableError, UnauthenticatedError } from "@/api";
import type { MMKV } from "@/storage";

import { backoffDelay } from "./backoff";
import { getJobHandler } from "./registry";
import {
  JobFailure,
  type EnqueueInput,
  type JobError,
  type JobType,
  type JsonValue,
  type QueueCounts,
  type QueueJob,
} from "./types";

export const QUEUE_JOBS_KEY = "jobs";

export interface SendQueueOptions {
  /** The (encrypted) storage; opened lazily. */
  storage: () => Promise<MMKV>;
  isOnline: () => boolean;
  now?: () => number;
  random?: () => number;
  newKey?: () => string;
  baseDelayMs?: number;
  maxDelayMs?: number;
  /** Automatic attempts before a job that keeps failing is marked failed (default 8). */
  maxAttempts?: number;
  /** How long sent jobs stay listed as "Sent" (default 1 h). */
  doneRetentionMs?: number;
  /** Timers (injectable for tests). */
  setTimer?: (callback: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
}

export interface FlushOptions {
  /** Send pending jobs now even if their backoff has not elapsed (reconnect, "Send now"). */
  resetBackoff?: boolean;
}

export interface FlushResult {
  sent: number;
  failed: number;
  retrying: number;
}

type Listener = () => void;

export function countJobs(jobs: readonly QueueJob[]): QueueCounts {
  const counts = { pending: 0, sending: 0, failed: 0, done: 0, waiting: 0 };
  for (const job of jobs) counts[job.status] += 1;
  counts.waiting = counts.pending + counts.sending + counts.failed;
  return counts;
}

/** Whether an error of a handler may go away by itself. */
export function classifyJobError(error: unknown): { retryable: boolean; error: JobError } {
  if (error instanceof ApiError) {
    const retryable =
      error instanceof RetryableError ||
      error instanceof RateLimitedError ||
      error instanceof UnauthenticatedError;
    return {
      retryable,
      error: {
        // No response: there is no server message to show.
        message: error.status === 0 ? null : error.message || null,
        status: error.status,
        code: error.code || null,
        reference: error.reference ?? null,
      },
    };
  }
  if (error instanceof JobFailure) {
    return {
      retryable: error.retryable,
      error: { message: error.message || null, status: null, code: null, reference: null },
    };
  }
  // Unknown failure (e.g. a native upload error): keep trying — nothing must be lost.
  return { retryable: true, error: { message: null, status: null, code: null, reference: null } };
}

export class SendQueue {
  private jobs: readonly QueueJob[] = [];
  private storage: MMKV | null = null;
  private readyPromise: Promise<void> | null = null;
  private flushing: Promise<FlushResult> | null = null;
  private flushAgain: FlushOptions | null = null;
  private timer: unknown = null;
  private disposed = false;
  private readonly listeners = new Set<Listener>();
  private readonly o: Required<SendQueueOptions>;

  constructor(options: SendQueueOptions) {
    this.o = {
      now: Date.now,
      random: Math.random,
      newKey: () => Crypto.randomUUID(),
      baseDelayMs: 2_000,
      maxDelayMs: 300_000,
      maxAttempts: 8,
      doneRetentionMs: 60 * 60 * 1_000,
      setTimer: (callback, ms) => setTimeout(callback, ms),
      clearTimer: (handle) => clearTimeout(handle as ReturnType<typeof setTimeout>),
      ...options,
    };
  }

  // ---- state for React (useSyncExternalStore) ----

  subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  /** The jobs, oldest first (a new array after each change). */
  getJobs = (): readonly QueueJob[] => this.jobs;

  counts(): QueueCounts {
    return countJobs(this.jobs);
  }

  // ---- lifecycle ----

  /** Load the persisted jobs (once). An attempt cut by an app kill goes back to pending. */
  ready(): Promise<void> {
    this.readyPromise ??= this.o
      .storage()
      .then((storage) => {
        this.storage = storage;
        const now = this.o.now();
        const restored = parseJobs(storage.getString(QUEUE_JOBS_KEY)).map((job) =>
          job.status === "sending"
            ? { ...job, status: "pending" as const, nextAttemptAt: now }
            : job,
        );
        this.commit(this.withoutExpiredDone(restored));
      })
      .catch((error: unknown) => {
        this.readyPromise = null;
        throw error;
      });
    return this.readyPromise;
  }

  /** Stop the retry timer (tests, sign-out). */
  dispose(): void {
    this.disposed = true;
    this.cancelTimer();
    this.listeners.clear();
  }

  // ---- commands ----

  async enqueue<T extends JobType>(input: EnqueueInput<T>): Promise<QueueJob<T>> {
    await this.ready();
    const now = this.o.now();
    const job: QueueJob<T> = {
      id: this.o.newKey(),
      type: input.type,
      orgId: input.orgId,
      payload: input.payload,
      idempotencyKey: this.o.newKey(),
      description: input.description ?? null,
      status: "pending",
      attempts: 0,
      nextAttemptAt: now,
      lastError: null,
      createdAt: now,
      updatedAt: now,
      result: null,
    };
    // Persisted before the first attempt.
    this.commit([...this.jobs, job as unknown as QueueJob]);
    void this.flush();
    return job;
  }

  /** Try a failed (or waiting) job again now; its idempotency key is kept. */
  async retry(id: string): Promise<boolean> {
    await this.ready();
    const job = this.jobs.find((item) => item.id === id);
    if (!job || job.status === "sending" || job.status === "done") return false;
    this.update(id, { status: "pending", attempts: 0, nextAttemptAt: this.o.now() });
    void this.flush();
    return true;
  }

  /** Delete a job that is not being sent. */
  async remove(id: string): Promise<boolean> {
    await this.ready();
    const job = this.jobs.find((item) => item.id === id);
    if (!job || job.status === "sending") return false;
    this.commit(this.jobs.filter((item) => item.id !== id));
    return true;
  }

  /** Forget every job (sign out). */
  async clear(): Promise<void> {
    await this.ready();
    this.cancelTimer();
    this.commit([]);
  }

  /** Forget the jobs of an organisation (access removed). */
  async removeOrg(orgId: string): Promise<void> {
    await this.ready();
    this.commit(this.jobs.filter((job) => job.orgId !== orgId));
  }

  /**
   * Send every due pending job, one at a time, while online. Concurrent calls share the running
   * flush (a call during a flush runs one more pass after it).
   */
  flush(options: FlushOptions = {}): Promise<FlushResult> {
    if (this.flushing) {
      this.flushAgain = { resetBackoff: !!(this.flushAgain?.resetBackoff || options.resetBackoff) };
      return this.flushing;
    }
    const run = async (): Promise<FlushResult> => {
      const total: FlushResult = { sent: 0, failed: 0, retrying: 0 };
      let pass: FlushOptions | null = options;
      while (pass) {
        this.flushAgain = null;
        const result = await this.flushPass(pass);
        total.sent += result.sent;
        total.failed += result.failed;
        total.retrying += result.retrying;
        pass = this.flushAgain;
      }
      return total;
    };
    this.flushing = run().finally(() => {
      this.flushing = null;
      this.scheduleNext();
    });
    return this.flushing;
  }

  // ---- internals ----

  private async flushPass({ resetBackoff = false }: FlushOptions): Promise<FlushResult> {
    await this.ready();
    const result: FlushResult = { sent: 0, failed: 0, retrying: 0 };
    if (resetBackoff) {
      const now = this.o.now();
      this.commit(
        this.jobs.map((job) => (job.status === "pending" ? { ...job, nextAttemptAt: now } : job)),
      );
    }
    const attempted = new Set<string>();
    for (;;) {
      if (this.disposed || !this.o.isOnline()) break;
      const now = this.o.now();
      const next = this.jobs.find(
        (job) =>
          job.status === "pending" &&
          job.nextAttemptAt <= now &&
          !attempted.has(job.id) &&
          getJobHandler(job.type) !== undefined,
      );
      if (!next) break;
      attempted.add(next.id);
      const outcome = await this.attempt(next);
      result[outcome] += 1;
    }
    this.commit(this.withoutExpiredDone(this.jobs));
    return result;
  }

  private async attempt(job: QueueJob): Promise<keyof FlushResult> {
    const handler = getJobHandler(job.type);
    if (!handler) return "retrying";
    this.update(job.id, { status: "sending", attempts: job.attempts + 1 });
    const sending = this.jobs.find((item) => item.id === job.id) ?? job;
    try {
      const value = await handler({
        job: sending,
        payload: sending.payload,
        orgId: sending.orgId,
        idempotencyKey: sending.idempotencyKey,
        headers: { "Idempotency-Key": sending.idempotencyKey },
      });
      this.update(job.id, {
        status: "done",
        lastError: null,
        result: (value ?? null) as JsonValue | null,
      });
      return "sent";
    } catch (raw) {
      const { retryable, error } = classifyJobError(raw);
      const current = this.jobs.find((item) => item.id === job.id);
      if (!current) return "failed"; // deleted meanwhile
      if (retryable && current.attempts < this.o.maxAttempts) {
        this.update(job.id, {
          status: "pending",
          lastError: error,
          nextAttemptAt:
            this.o.now() +
            backoffDelay(current.attempts, {
              baseMs: this.o.baseDelayMs,
              maxMs: this.o.maxDelayMs,
              random: this.o.random,
            }),
        });
        return "retrying";
      }
      this.update(job.id, { status: "failed", lastError: error });
      return "failed";
    }
  }

  private scheduleNext(): void {
    this.cancelTimer();
    // Offline: the reconnect listener flushes. Jobs without a handler wait for registration.
    if (this.disposed || !this.o.isOnline()) return;
    const due = this.jobs
      .filter((job) => job.status === "pending" && getJobHandler(job.type) !== undefined)
      .map((job) => job.nextAttemptAt);
    if (!due.length) return;
    const wait = Math.max(0, Math.min(...due) - this.o.now());
    this.timer = this.o.setTimer(() => {
      this.timer = null;
      void this.flush();
    }, wait);
  }

  private cancelTimer(): void {
    if (this.timer !== null) this.o.clearTimer(this.timer);
    this.timer = null;
  }

  private withoutExpiredDone(jobs: readonly QueueJob[]): readonly QueueJob[] {
    const oldest = this.o.now() - this.o.doneRetentionMs;
    const kept = jobs.filter((job) => job.status !== "done" || job.updatedAt >= oldest);
    return kept.length === jobs.length ? jobs : kept;
  }

  private update(id: string, patch: Partial<QueueJob>): void {
    const updatedAt = this.o.now();
    this.commit(this.jobs.map((job) => (job.id === id ? { ...job, ...patch, updatedAt } : job)));
  }

  private commit(jobs: readonly QueueJob[]): void {
    if (jobs === this.jobs) return;
    this.jobs = jobs;
    this.storage?.set(QUEUE_JOBS_KEY, JSON.stringify(jobs));
    this.listeners.forEach((listener) => listener());
  }
}

function parseJobs(raw: string | undefined): QueueJob[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value) ? (value as QueueJob[]) : [];
  } catch {
    return [];
  }
}

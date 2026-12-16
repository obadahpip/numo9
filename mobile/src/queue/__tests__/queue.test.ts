// Y-01-T23: the send queue (ADR-0024) — persisted jobs, one idempotency key per job, backoff with
// jitter, flush on reconnect, never duplicated.
import * as BackgroundTask from "expo-background-task";
import * as TaskManager from "expo-task-manager";

import { unwrap } from "@/api";
import { resetConnectivityForTests } from "@/net";
import {
  backoffDelay,
  classifyJobError,
  clearJobHandlers,
  createSendQueue,
  JobFailure,
  QUEUE_BACKGROUND_TASK,
  QUEUE_JOBS_KEY,
  registerJobHandler,
  registerQueueBackgroundTask,
  runBackgroundFlush,
  SEND_QUEUE_STORAGE_ID,
  setSendQueueForTests,
  startQueue,
  type JsonObject,
  type SendQueue,
} from "@/queue";
import { openEncryptedStorage, resetStorageForTests } from "@/storage";
import { createTestApiClient } from "@/test/api";
import { mmkvEntries, resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";

const ORG = "11111111-1111-4111-8111-111111111111";
const queues: SendQueue[] = [];

function newQueue(options: Parameters<typeof createSendQueue>[0] = {}) {
  const queue = createSendQueue({ baseDelayMs: 5, maxDelayMs: 20, ...options });
  queues.push(queue);
  return queue;
}

/**
 * The backend's idempotency store (W-01): the first request with a key creates the record; a
 * replay with the same key returns the stored response. `loseFirstResponseOf` simulates a
 * response lost on the way back (record created, client sees 503).
 */
function captureServer({ loseFirstResponseOf }: { loseFirstResponseOf?: string } = {}) {
  const stored = new Map<string, { id: string; name: string }>();
  const requests: string[] = [];
  let lost = false;
  server.use(
    http.post(apiUrl("/api/v1/o/:org/expense-claims"), async ({ request }) => {
      const key = request.headers.get("Idempotency-Key") ?? "";
      requests.push(key);
      const body = (await request.json()) as { name: string };
      let record = stored.get(key);
      if (!record) {
        record = { id: `claim-${stored.size + 1}`, name: body.name };
        stored.set(key, record);
        if (body.name === loseFirstResponseOf && !lost) {
          lost = true;
          return HttpResponse.json({ detail: "Gateway timeout" }, { status: 503 });
        }
      }
      return HttpResponse.json(record, { status: 201 });
    }),
  );
  return { stored, requests };
}

function registerExpenseHandler() {
  const api = createTestApiClient();
  return registerJobHandler("expense-draft", async ({ payload, orgId, headers }) => {
    const created = await unwrap(
      api.POST("/api/v1/o/{org}/expense-claims", {
        params: { path: { org: orgId } },
        body: payload as never,
        headers,
      }),
    );
    return (created as { id: string }).id;
  });
}

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  clearJobHandlers();
  setNetworkOnline(true);
});

afterEach(() => {
  queues.splice(0).forEach((queue) => queue.dispose());
  setSendQueueForTests(null);
});

test("acceptance: 3 jobs enqueued offline → reconnect → 3 sends, 0 duplicates", async () => {
  registerExpenseHandler();
  const { stored, requests } = captureServer({ loseFirstResponseOf: "Taxi" });
  const queue = newQueue();
  const stop = startQueue(queue);
  setNetworkOnline(false);

  for (const name of ["Lunch", "Taxi", "Hotel"]) {
    await queue.enqueue({ type: "expense-draft", orgId: ORG, payload: { name } });
  }
  await queue.flush();
  expect(requests).toHaveLength(0);
  expect(queue.counts()).toMatchObject({ pending: 3, waiting: 3 });

  setNetworkOnline(true); // NetInfo reconnect → flush with backoff reset
  await waitForCondition(() => queue.counts().done === 3);
  stop();

  // Taxi's first response was lost: it was sent twice with the SAME key; the server kept one.
  expect(stored.size).toBe(3);
  expect(new Set(requests).size).toBe(3);
  expect(requests).toHaveLength(4);
  const jobs = queue.getJobs();
  expect(jobs.map((job) => job.result)).toEqual(["claim-1", "claim-2", "claim-3"]);
  expect(new Set(jobs.map((job) => job.idempotencyKey))).toEqual(new Set(requests));
});

test("jobs are persisted before the first attempt and survive an app kill", async () => {
  setNetworkOnline(false);
  const first = newQueue();
  const job = await first.enqueue({
    type: "capture-upload",
    orgId: ORG,
    payload: { uri: "file:///receipt.jpg" },
    description: "receipt.jpg",
  });
  const onDisk = JSON.parse(String(mmkvEntries(SEND_QUEUE_STORAGE_ID).get(QUEUE_JOBS_KEY)));
  expect(onDisk).toHaveLength(1);
  first.dispose(); // app killed

  resetStorageForTests();

  const reopened = newQueue();
  await reopened.ready();
  const [restored] = reopened.getJobs();
  expect(restored).toMatchObject({
    id: job.id,
    idempotencyKey: job.idempotencyKey,
    status: "pending",
    description: "receipt.jpg",
    payload: { uri: "file:///receipt.jpg" },
  });
});

test("an attempt cut by an app kill ('sending' on disk) goes back to pending with its key", async () => {
  setNetworkOnline(false);
  const first = newQueue();
  const job = await first.enqueue({ type: "leave-draft", orgId: ORG, payload: {} });
  first.dispose();
  resetStorageForTests();
  // Rewrite the stored job as in flight.
  const storage = await openEncryptedStorage(SEND_QUEUE_STORAGE_ID);
  storage.set(QUEUE_JOBS_KEY, JSON.stringify([{ ...job, status: "sending" }]));
  resetStorageForTests();

  const reopened = newQueue();
  await reopened.ready();
  expect(reopened.getJobs()[0]).toMatchObject({
    status: "pending",
    idempotencyKey: job.idempotencyKey,
  });
});

test("a definitive 4xx marks the job failed with the server's reason; retry() resends with the same key", async () => {
  const keys: string[] = [];
  let refuse = true;
  server.use(
    http.post(apiUrl("/api/v1/o/:org/expense-claims"), ({ request }) => {
      keys.push(request.headers.get("Idempotency-Key") ?? "");
      if (refuse) {
        return HttpResponse.json(
          { detail: "The receipt image can’t be read.", code: "unreadable_receipt" },
          { status: 400, headers: { "X-Request-ID": "mob-abc123" } },
        );
      }
      return HttpResponse.json({ id: "claim-9" }, { status: 201 });
    }),
  );
  registerExpenseHandler();
  const queue = newQueue();
  const job = await queue.enqueue({ type: "expense-draft", orgId: ORG, payload: { name: "x" } });
  await queue.flush();
  expect(queue.getJobs()[0]).toMatchObject({
    status: "failed",
    attempts: 1,
    lastError: {
      status: 400,
      code: "unreadable_receipt",
      message: "The receipt image can’t be read.",
      reference: "mob-abc123",
    },
  });

  refuse = false;
  expect(await queue.retry(job.id)).toBe(true);
  await waitForCondition(() => queue.getJobs()[0]?.status === "done");
  expect(keys).toEqual([job.idempotencyKey, job.idempotencyKey]);
});

test("retryable failures back off exponentially with jitter, then fail after maxAttempts", async () => {
  let calls = 0;
  registerJobHandler("timesheet-entry", async () => {
    calls += 1;
    throw new JobFailure("Server busy", { retryable: true });
  });
  let now = 1_000_000;
  const queue = newQueue({
    now: () => now,
    random: () => 0.5,
    baseDelayMs: 2_000,
    maxDelayMs: 300_000,
    maxAttempts: 3,
    setTimer: () => 0,
    clearTimer: () => undefined,
  });
  await queue.enqueue({ type: "timesheet-entry", orgId: ORG, payload: { hours: "7.5" } });
  await queue.flush();
  // attempt 1 failed → next in 2 s × (0.5 + 0.5 × 0.5) = 1.5 s
  expect(queue.getJobs()[0]).toMatchObject({
    status: "pending",
    attempts: 1,
    nextAttemptAt: now + 1_500,
  });
  await queue.flush(); // not due yet
  expect(calls).toBe(1);
  now += 1_500;
  await queue.flush();
  expect(queue.getJobs()[0]).toMatchObject({ attempts: 2, nextAttemptAt: now + 3_000 });
  now += 3_000;
  await queue.flush();
  expect(queue.getJobs()[0]).toMatchObject({ status: "failed", attempts: 3 });
  expect(calls).toBe(3);
});

test("backoffDelay: doubles, is capped, and stays within [half, full] of the step", () => {
  expect(backoffDelay(1, { baseMs: 1000, random: () => 0 })).toBe(500);
  expect(backoffDelay(1, { baseMs: 1000, random: () => 0.999999 })).toBe(1000);
  expect(backoffDelay(4, { baseMs: 1000, random: () => 1 })).toBe(8000);
  expect(backoffDelay(30, { baseMs: 1000, maxMs: 60_000, random: () => 1 })).toBe(60_000);
});

test("classifyJobError: network/5xx/429/401 retry; other 4xx and permanent failures do not", async () => {
  const api = createTestApiClient();
  const errorFor = async (status: number) => {
    server.use(
      http.get(apiUrl("/api/v1/me"), () =>
        HttpResponse.json(
          { detail: `status ${status}` },
          { status, headers: { "Retry-After": "120" } },
        ),
      ),
    );
    return unwrap(api.GET("/api/v1/me")).catch((error: unknown) => error);
  };
  server.use(http.get(apiUrl("/api/v1/me"), () => HttpResponse.error()));
  const network = await unwrap(api.GET("/api/v1/me")).catch((error: unknown) => error);
  expect(classifyJobError(network)).toMatchObject({
    retryable: true,
    error: { status: 0, message: null },
  });
  expect(classifyJobError(await errorFor(503)).retryable).toBe(true);
  expect(classifyJobError(await errorFor(429)).retryable).toBe(true);
  expect(classifyJobError(await errorFor(404)).retryable).toBe(false);
  expect(classifyJobError(await errorFor(409)).retryable).toBe(false);
  expect(classifyJobError(new JobFailure("File missing", { retryable: false }))).toMatchObject({
    retryable: false,
    error: { message: "File missing" },
  });
  expect(classifyJobError(new Error("native")).retryable).toBe(true);
});

test("a job whose handler is not registered yet waits (not attempted, not failed)", async () => {
  const queue = newQueue();
  await queue.enqueue({ type: "invoice-draft", orgId: ORG, payload: {} as JsonObject });
  await queue.flush();
  expect(queue.getJobs()[0]).toMatchObject({ status: "pending", attempts: 0 });
});

test("remove() deletes a waiting job; removeOrg() and clear() purge", async () => {
  setNetworkOnline(false);
  const queue = newQueue();
  const a = await queue.enqueue({ type: "leave-draft", orgId: ORG, payload: {} });
  await queue.enqueue({ type: "leave-draft", orgId: "other-org", payload: {} });
  expect(await queue.remove(a.id)).toBe(true);
  expect(queue.getJobs()).toHaveLength(1);
  await queue.removeOrg("other-org");
  expect(queue.getJobs()).toHaveLength(0);
  await queue.enqueue({ type: "leave-draft", orgId: ORG, payload: {} });
  await queue.clear();
  expect(queue.getJobs()).toHaveLength(0);
});

test("background task: defined at import, registered best effort, flushes the queue", async () => {
  expect(TaskManager.defineTask).toHaveBeenCalledWith(QUEUE_BACKGROUND_TASK, runBackgroundFlush);
  expect(await registerQueueBackgroundTask()).toBe(true);
  expect(BackgroundTask.registerTaskAsync).toHaveBeenCalledWith(QUEUE_BACKGROUND_TASK, {
    minimumInterval: 15,
  });

  registerExpenseHandler();
  const { stored } = captureServer();
  setNetworkOnline(false);
  const queue = newQueue();
  setSendQueueForTests(queue);
  await queue.enqueue({ type: "expense-draft", orgId: ORG, payload: { name: "Parking" } });
  setNetworkOnline(true);
  expect(await runBackgroundFlush()).toBe(BackgroundTask.BackgroundTaskResult.Success);
  expect(stored.size).toBe(1);
});

async function waitForCondition(check: () => boolean, timeoutMs = 3_000) {
  const start = Date.now();
  while (!check()) {
    if (Date.now() - start > timeoutMs) throw new Error("condition not met in time");
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
}

// Y-02-T33: capture upload through the send queue — the resumable session (create → PUT parts
// with progress → complete) against a stateful MSW server: multipart flow, resume after a dropped
// part and after an app kill (a new queue over the same storage), airplane mode → reconnect, the
// job's organisation kept after a switch, expired part URLs, "parts missing" on complete, refusals,
// and 0 duplicate sessions (idempotency key = the job's key).
import {
  clearJobHandlers,
  createSendQueue,
  getSendQueue,
  registerJobHandler,
  setSendQueueForTests,
  type SendQueue,
} from "@/queue";
import { resetConnectivityForTests } from "@/net";
import { createTestApiClient } from "@/test/api";
import { fakeCaptureServices, resetCaptureServices, uploadServer } from "@/test/capture";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { notificationsMock } from "@/test/push";
import { ORG_IDS } from "@/test/shell";

import { captureHistory, clearCaptureHistory } from "../history";
import { CaptureTooLargeError, queueCapture } from "../queueCapture";
import { captureServices } from "../services";
import { createCaptureUploadHandler, type CaptureUploadPayload } from "../upload/captureUpload";
import { useUploadProgressStore } from "../upload/progress";

const mockPositiveMoment = jest.fn(async () => "notYet" as const);
jest.mock("@/review", () => ({
  ...jest.requireActual<object>("@/review"),
  recordPositiveMoment: (...args: unknown[]) => mockPositiveMoment(...(args as [])),
}));

const PART = 1000;
const queues: SendQueue[] = [];

function newQueue(): SendQueue {
  const queue = createSendQueue({ baseDelayMs: 5, maxDelayMs: 20, random: () => 0 });
  queues.push(queue);
  setSendQueueForTests(queue);
  return queue;
}

let activeOrg: string = ORG_IDS.birch;
function useHandler() {
  const api = createTestApiClient({ activeOrg: () => activeOrg });
  registerJobHandler(
    "capture-upload",
    createCaptureUploadHandler({ api: () => api, services: captureServices }),
  );
}

/** A kept file of `size` bytes, queued as a camera capture. */
async function capture(size: number, name = "Receipt.jpg", org: string = ORG_IDS.birch) {
  const source = `file:///cache/source-${name}`;
  const bytes = new Uint8Array(size);
  if (size < 100_000) bytes.forEach((_, i) => (bytes[i] = i % 251));
  fakeFiles.set(source, bytes);
  return queueCapture({
    orgId: org,
    file: { uri: source, name, mimeType: "image/jpeg" },
    hash: "0f0f0f0f0f0f0f0f",
    source: "camera",
  });
}

let fakeFiles: Map<string, Uint8Array>;

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  clearJobHandlers();
  clearCaptureHistory();
  setNetworkOnline(true);
  activeOrg = ORG_IDS.birch;
  fakeFiles = fakeCaptureServices().files;
  useUploadProgressStore.setState({ byJob: {} });
  // The push permission is asked after the first capture: refused here (no token registration).
  notificationsMock().__setPermission({ granted: false, canAskAgain: false, status: "denied" });
  useHandler();
});

afterEach(() => {
  queues.splice(0).forEach((queue) => queue.dispose());
  setSendQueueForTests(null);
  resetCaptureServices();
});

async function settle(queue: SendQueue, done: (q: SendQueue) => boolean, rounds = 50) {
  for (let i = 0; i < rounds && !done(queue); i += 1) {
    await queue.flush({ resetBackoff: true });
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
}

test("multipart flow: create → PUT every part → complete; file deleted; result kept", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const queue = newQueue();
  const seen: number[] = [];
  const stop = useUploadProgressStore.subscribe((state) => {
    const progress = Object.values(state.byJob)[0];
    if (progress) seen.push(progress.sent);
  });

  const job = await capture(2500);
  await settle(queue, (q) => q.getJobs().every((j) => j.status === "done"));
  stop();

  const done = queue.getJobs().find((j) => j.id === job.id)!;
  expect(done.status).toBe("done");
  expect(api.created).toHaveLength(1);
  const session = api.sessions.get(api.created[0]!)!;
  expect(session.key).toBe(job.idempotencyKey);
  expect(session.org).toBe(ORG_IDS.birch);
  expect(session.size).toBe(2500);
  expect(session.sha256).toMatch(/^[0-9a-f]{64}$/);
  expect(api.putCalls.map((p) => [p.part, p.bytes])).toEqual([
    [1, 1000],
    [2, 1000],
    [3, 500],
  ]);
  expect(api.completeCalls).toEqual([session.id]);
  expect(done.result).toEqual({
    session: session.id,
    document: session.documentId,
    duplicate: false,
  });
  // Progress went up part by part (half a part, then the whole part) to the whole file.
  expect(seen).toEqual(expect.arrayContaining([0, 500, 1000, 1500, 2000, 2250, 2500]));
  expect(seen.at(-1)).toBe(2500);
  // The kept copy is gone once uploaded; the progress entry is cleared.
  const payload = done.payload as unknown as CaptureUploadPayload;
  expect(fakeFiles.has(payload.fileUri)).toBe(false);
  expect(useUploadProgressStore.getState().byJob[job.id]).toBeUndefined();
});

test("a dropped part resumes: same session, only the missing parts again, 0 duplicates", async () => {
  const api = uploadServer({ partSize: PART, failPartOnce: { 2: 0 } });
  server.use(...api.handlers);
  const queue = newQueue();
  const job = await capture(3000);
  await settle(queue, (q) => q.getJobs()[0]?.status === "done");

  expect(queue.getJobs()[0]!.status).toBe("done");
  expect(queue.getJobs()[0]!.attempts).toBe(2);
  expect(api.created).toHaveLength(1); // the retry got the same session back
  expect(api.putCalls.map((p) => p.part)).toEqual([1, 2, 3]); // part 1 not sent twice
  expect(api.sessions.get(api.created[0]!)!.key).toBe(job.idempotencyKey);
});

test("app killed mid-upload: the restarted queue resumes the same session", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const first = newQueue();
  // The phone dies after part 1: its PUT never returns.
  let kill: (() => void) | null = null;
  const files = captureServices().files;
  const realPut = files.putPart.bind(files);
  let calls = 0;
  files.putPart = async (uri, part, onProgress) => {
    calls += 1;
    if (calls === 2) {
      await new Promise<void>((resolve) => {
        kill = resolve;
      });
      throw new Error("killed");
    }
    return realPut(uri, part, onProgress);
  };
  const job = await capture(2000);
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(first.getJobs()[0]!.status).toBe("sending");
  expect(api.putCalls.map((p) => p.part)).toEqual([1]);

  // A new process: a new queue reads the persisted jobs ("sending" → pending), same key.
  first.dispose();
  files.putPart = realPut;
  const second = newQueue();
  await second.ready();
  expect(second.getJobs()[0]).toMatchObject({
    id: job.id,
    status: "pending",
    idempotencyKey: job.idempotencyKey,
  });
  await settle(second, (q) => q.getJobs()[0]?.status === "done");
  (kill as (() => void) | null)?.();

  expect(second.getJobs()[0]!.status).toBe("done");
  expect(api.created).toHaveLength(1);
  expect(api.putCalls.map((p) => p.part)).toEqual([1, 2]);
  expect(api.completeCalls).toHaveLength(1);
});

test("airplane mode: 3 captures wait, then upload after reconnect — 3 sessions, 0 duplicates", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const queue = newQueue();
  setNetworkOnline(false);
  await capture(800, "A.jpg");
  await capture(900, "B.jpg");
  await capture(700, "C.jpg");
  await queue.flush();
  expect(api.created).toHaveLength(0);
  expect(queue.counts().waiting).toBe(3);

  setNetworkOnline(true);
  await settle(queue, (q) => q.getJobs().every((j) => j.status === "done"));
  // A second flush (reconnect twice, foreground) sends nothing again.
  await queue.flush({ resetBackoff: true });

  expect(queue.getJobs().map((j) => j.status)).toEqual(["done", "done", "done"]);
  expect(api.created).toHaveLength(3);
  expect(new Set([...api.sessions.values()].map((s) => s.key)).size).toBe(3);
  expect(api.completeCalls).toHaveLength(3);
});

test("the job's organisation is kept after the person switched", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const queue = newQueue();
  setNetworkOnline(false);
  await capture(500, "Birch.jpg", ORG_IDS.birch);
  activeOrg = ORG_IDS.alder; // switched before the connection came back
  setNetworkOnline(true);
  await settle(queue, (q) => q.getJobs()[0]?.status === "done");
  expect(api.sessions.get(api.created[0]!)!.org).toBe(ORG_IDS.birch);
});

test("expired part URLs: the session is read again for fresh ones", async () => {
  const api = uploadServer({ partSize: PART, failPartOnce: { 1: 403 } });
  server.use(...api.handlers);
  const queue = newQueue();
  await capture(1500);
  await settle(queue, (q) => q.getJobs()[0]?.status === "done");
  expect(queue.getJobs()[0]!.status).toBe("done");
  expect(queue.getJobs()[0]!.attempts).toBe(1); // handled inside one attempt
  expect(api.putCalls.map((p) => p.part)).toEqual([1, 2]);
});

test("complete answers 'parts missing': the missing part is sent, then complete again", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const queue = newQueue();
  // The bucket lost part 2 after it was PUT (the 409 names it).
  const files = captureServices().files;
  const realPut = files.putPart.bind(files);
  let dropped = false;
  files.putPart = async (uri, part, onProgress) => {
    await realPut(uri, part, onProgress);
    const session = [...api.sessions.values()][0]!;
    if (!dropped && part.offset === PART) {
      dropped = true;
      session.parts.delete(2);
    }
  };
  await capture(2000);
  await settle(queue, (q) => q.getJobs()[0]?.status === "done");
  expect(queue.getJobs()[0]!.status).toBe("done");
  expect(api.putCalls.map((p) => p.part)).toEqual([1, 2, 2]);
  expect(api.completeCalls).toHaveLength(2);
});

test("a refusal fails the job with the server's reason; the file stays for a retry", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const queue = newQueue();
  setNetworkOnline(false);
  const job = await capture(1000);
  // The server refuses the size it is told (tampered payload → 413 files.too_large).
  queue.getJobs()[0]!.payload.size = 26 * 1024 * 1024;
  setNetworkOnline(true);
  await settle(queue, (q) => q.getJobs()[0]?.status === "failed");
  const failed = queue.getJobs()[0]!;
  expect(failed.status).toBe("failed");
  expect(failed.lastError).toMatchObject({ status: 413, code: "files.too_large" });
  expect(failed.lastError?.message).toBe("Files can be up to 25 MB.");
  expect(fakeFiles.has((job.payload as unknown as CaptureUploadPayload).fileUri)).toBe(true);
});

test("the file gone from the phone fails at once, without retrying", async () => {
  const api = uploadServer({ partSize: PART });
  server.use(...api.handlers);
  const queue = newQueue();
  setNetworkOnline(false);
  const job = await capture(1000);
  fakeFiles.delete((job.payload as unknown as CaptureUploadPayload).fileUri);
  setNetworkOnline(true);
  await settle(queue, (q) => q.getJobs()[0]?.status === "failed");
  expect(queue.getJobs()[0]!.lastError?.message).toBe(
    "The file is no longer on this phone. Capture or import it again.",
  );
  expect(api.created).toHaveLength(0);
});

test("queueCapture: keeps a copy, refuses > 25 MB, remembers the hash, asks for push once", async () => {
  newQueue();
  setNetworkOnline(false);
  const n = notificationsMock();
  n.__setPermission(
    { granted: false, canAskAgain: true, status: "undetermined" },
    { granted: false, canAskAgain: false, status: "denied" },
  );
  const job = await capture(1200);
  const payload = job.payload as unknown as CaptureUploadPayload;
  expect(payload).toMatchObject({ name: "Receipt.jpg", size: 1200, pages: 1, source: "camera" });
  expect(payload.fileUri).toContain("/documents/captures/");
  expect(captureHistory()).toEqual([
    { orgId: ORG_IDS.birch, hash: "0f0f0f0f0f0f0f0f", capturedAt: payload.capturedAt },
  ]);
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(n.requestPermissionsAsync).toHaveBeenCalledTimes(1);
  // Y-04-T25: a saved capture is a positive moment for the store review prompt.
  expect(mockPositiveMoment).toHaveBeenCalledWith("capture");

  await expect(capture(25 * 1024 * 1024 + 1, "Huge.jpg")).rejects.toBeInstanceOf(
    CaptureTooLargeError,
  );
  expect(getSendQueue().getJobs()).toHaveLength(1);
});

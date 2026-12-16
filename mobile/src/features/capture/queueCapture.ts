// Y-02-T29…T33: hand a captured or imported file to the send queue.
//
//   const match = checkDuplicate(orgId, page.hash);     // warn first (90-day guard)
//   await queueCapture({ orgId, file, hash, pages: 2, source: "camera" });
//
// The file is copied into the app's own capture folder first (the camera / picker cache can be
// cleaned by the OS before the upload runs), measured, hashed (SHA-256 for the server check),
// then queued with its own idempotency key; the perceptual hash is remembered for the duplicate
// guard. After the person's first capture the app asks for notifications (Y-01-T27) — that is
// when "Receipt ready to review" means something.
import { requestPushPermissionAfter } from "@/push";
import { enqueue, type QueueJob } from "@/queue";
import { recordPositiveMoment } from "@/review";

import { findDuplicate, recordCapture, type DuplicateMatch } from "./history";
import { captureServices } from "./services";
import type { CaptureSource } from "./upload/captureUpload";

/** The server's limit (A-06): larger files are refused before anything is queued. */
export const MAX_FILE_BYTES = 25 * 1024 * 1024;

export class CaptureTooLargeError extends Error {
  readonly size: number;
  constructor(size: number) {
    super("file larger than 25 MB");
    this.name = "CaptureTooLargeError";
    this.size = size;
  }
}

export interface CaptureFileInput {
  uri: string;
  name: string;
  mimeType: string;
}

export interface QueueCaptureInput {
  orgId: string;
  file: CaptureFileInput;
  /** Perceptual hash (photos), null for PDFs. */
  hash: string | null;
  pages?: number;
  source: CaptureSource;
}

export function checkDuplicate(orgId: string, hash: string | null): DuplicateMatch | null {
  if (!hash) return null;
  return findDuplicate(orgId, hash, captureServices().now());
}

export async function queueCapture({
  orgId,
  file,
  hash,
  pages = 1,
  source,
}: QueueCaptureInput): Promise<QueueJob<"capture-upload">> {
  const { files, now } = captureServices();
  const kept = await files.keep(file.uri, file.name);
  if (kept.size > MAX_FILE_BYTES) {
    files.remove(kept.uri);
    throw new CaptureTooLargeError(kept.size);
  }
  const sha256 = await files.sha256(kept.uri);
  const capturedAt = now();
  const job = await enqueue({
    type: "capture-upload",
    orgId,
    description: file.name,
    payload: {
      fileUri: kept.uri,
      name: file.name,
      contentType: file.mimeType,
      size: kept.size,
      sha256,
      hash,
      pages,
      source,
      capturedAt,
    },
  });
  if (hash) recordCapture({ orgId, hash, capturedAt }, capturedAt);
  void requestPushPermissionAfter("capture");
  // Y-04-T25: a capture saved for sending is a positive moment (the review prompt after the 3rd).
  void recordPositiveMoment("capture");
  return job;
}

/** "Receipt 2026-12-16 10.42.jpg" — a name the person recognises in the queue and the inbox. */
export function captureFileName(at: number, extension: "jpg" | "pdf", label = "Receipt"): string {
  const d = new Date(at);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${label} ${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(
    d.getHours(),
  )}.${pad(d.getMinutes())}.${pad(d.getSeconds())}.${extension}`;
}

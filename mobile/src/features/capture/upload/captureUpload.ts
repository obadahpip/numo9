// Y-02-T33: the send-queue job "capture-upload" — one receipt file into the active organisation's
// documents inbox through the resumable upload session (Y-02-T32, backend numo9.files):
//
//   POST /api/v1/documents/upload-sessions  {filename, content_type, size, sha256,
//                                            idempotency_key = the job's key}
//   PUT  <presigned part URL> × the parts not yet held by the bucket (progress per byte)
//   POST /api/v1/documents/upload-sessions/<id>/complete  → document (virus scan → E-05 reading)
//
// - 0 duplicates: the session key is the job's idempotency key, created once at enqueue — a
//   retry, a reconnect or a restart after an app kill gets the SAME session back with the parts
//   already uploaded marked done, and only the missing ones are sent; completing twice answers the
//   first result.
// - The organisation is the one the receipt was captured in (`X-Numo9-Org` of the job), even if
//   the person switched since.
// - Expired part URLs (403 from the bucket) → the session is read again for fresh URLs; a 409
//   "parts missing" on complete → the missing parts are sent, then complete again.
// - Network, 5xx, 429 and bucket failures are retried by the queue (backoff); a refusal (too
//   large, type, checksum, expired session) fails the job with the server's reason.
// - Done → the kept file is deleted from the phone. The server sends the push "Receipt ready to
//   review" when the reading finishes (numo9.capture.notify), opening /captures/<item>.
import { ConflictError, unwrap, type ApiClient, type Schema } from "@/api";
import { catalogueMessage, initialLocale } from "@/i18n";
import { JobFailure, type JobContext, type JsonValue } from "@/queue";
import { useShellPrefs } from "@/shell/prefs";

import { PartUploadError, type CaptureServices } from "../services";

import { clearUploadProgress, reportUploadProgress } from "./progress";

export const UPLOAD_SESSIONS_PATH = "/api/v1/documents/upload-sessions";

export type CaptureSource = "camera" | "scanner" | "import" | "share";

/**
 * The persisted payload of a capture-upload job (a JSON object; not declared on `JobPayloads` so
 * the queue's own tests keep their free-form capture payloads).
 */
export type CaptureUploadPayload = {
  /** The file in the app's capture folder. */
  fileUri: string;
  name: string;
  contentType: string;
  size: number;
  /** Hex SHA-256 of the file (the server checks it on complete). */
  sha256: string;
  /** Perceptual hash of the first page (images), else null. */
  hash: string | null;
  pages: number;
  source: CaptureSource;
  /** Epoch ms. */
  capturedAt: number;
};

/** What a finished job keeps (`job.result`). */
export interface CaptureUploadResult {
  session: string;
  document: string | null;
  duplicate: boolean;
  [key: string]: JsonValue;
}

type Session = Schema<"UploadSession">;

export interface CaptureUploadDeps {
  api: () => ApiClient;
  services: () => CaptureServices;
  /** Rounds of "send missing parts → complete" before giving the attempt back to the queue. */
  maxRounds?: number;
}

/** A message of the capture namespace in the person's language (outside React). */
export function captureMessage(key: string): string {
  const locale = initialLocale(useShellPrefs.getState().profileLocale);
  return (
    catalogueMessage(locale, `mobileCapture.${key}`) ??
    catalogueMessage("en-CA", `mobileCapture.${key}`) ??
    key
  );
}

function bytesDone(session: Session): number {
  return session.parts.filter((part) => part.done).reduce((sum, part) => sum + part.size, 0);
}

export function createCaptureUploadHandler({ api, services, maxRounds = 3 }: CaptureUploadDeps) {
  return async function sendCapture(
    context: JobContext<"capture-upload">,
  ): Promise<CaptureUploadResult> {
    const { orgId, idempotencyKey, job } = context;
    const payload = context.payload as unknown as CaptureUploadPayload;
    const { files } = services();
    const client = api();
    if (!files.exists(payload.fileUri)) {
      throw new JobFailure(captureMessage("upload.fileMissing"), { retryable: false });
    }
    const header = { "X-Numo9-Org": orgId };
    const read = async (id: string) =>
      unwrap(
        client.GET("/api/v1/documents/upload-sessions/{public_id}", {
          params: { header, path: { public_id: id } },
        }),
      );

    let session: Session = await unwrap(
      client.POST(UPLOAD_SESSIONS_PATH, {
        params: { header },
        headers: context.headers,
        body: {
          filename: payload.name,
          content_type: payload.contentType,
          size: payload.size,
          sha256: payload.sha256,
          idempotency_key: idempotencyKey,
        },
      }),
    );
    const total = session.size;

    for (let round = 0; round < maxRounds; round += 1) {
      if (session.status === "completed") break;
      if (session.status !== "open") {
        throw new JobFailure(captureMessage("upload.expired"), { retryable: false });
      }
      let sent = bytesDone(session);
      reportUploadProgress(job.id, sent, total);
      let refreshed = false;
      for (const part of session.parts) {
        if (part.done || !part.url) continue;
        const base = sent;
        try {
          await files.putPart(
            payload.fileUri,
            {
              offset: (part.number - 1) * session.part_size,
              length: part.size,
              url: part.url,
              fileSize: session.size,
            },
            (partSent) => reportUploadProgress(job.id, base + partSent, total),
          );
        } catch (error) {
          if (error instanceof PartUploadError && error.expired) {
            session = await read(session.id); // fresh URLs; the parts sent so far are kept
            refreshed = true;
            break;
          }
          throw error; // network / bucket error: the queue retries the job (same session)
        }
        sent = base + part.size;
        reportUploadProgress(job.id, sent, total);
      }
      if (refreshed) continue;
      try {
        session = await unwrap(
          client.POST("/api/v1/documents/upload-sessions/{public_id}/complete", {
            params: { header, path: { public_id: session.id } },
            headers: context.headers,
          }),
        );
        break;
      } catch (error) {
        if (error instanceof ConflictError && error.code === "files.upload_session.incomplete") {
          session = await read(session.id);
          continue;
        }
        throw error;
      }
    }
    if (session.status !== "completed") {
      throw new JobFailure(captureMessage("upload.incomplete"), { retryable: true });
    }
    reportUploadProgress(job.id, total, total);
    files.remove(payload.fileUri);
    clearUploadProgress(job.id);
    return {
      session: session.id,
      document: session.document?.id ?? null,
      duplicate: session.document?.duplicate ?? false,
    };
  };
}

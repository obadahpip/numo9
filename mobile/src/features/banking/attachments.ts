// Y-02-T10: the attachment strip's upload — a photo (camera or library) or a file goes to the
// organisation's documents inbox through the resumable upload sessions (Y-02-T32,
// /api/v1/documents/upload-sessions): create the session (name, type, size, SHA-256, one
// idempotency key per file), PUT each part to its presigned URL, complete → the document id the
// spend / receive money request lists in `attachments`. Ledger posting stays online-only, so an
// attachment is uploaded while the form is open (not queued); a failed one can be retried or
// removed.
import * as Crypto from "expo-crypto";
import { File } from "expo-file-system";
import * as ImagePicker from "expo-image-picker";

import { unwrap, type ApiClient, type Schema } from "@/api";

export interface PickedFile {
  uri: string;
  name: string;
  mimeType: string;
}

export type UploadSession = Schema<"UploadSession">;

/** Ask for a photo of the receipt (camera, or the library when `source` is "library"). */
export async function pickPhoto(source: "camera" | "library"): Promise<PickedFile | null> {
  const permission =
    source === "camera"
      ? await ImagePicker.requestCameraPermissionsAsync()
      : await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!permission.granted) throw new AttachmentPermissionError(source);
  const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.7 };
  const result =
    source === "camera"
      ? await ImagePicker.launchCameraAsync(options)
      : await ImagePicker.launchImageLibraryAsync(options);
  const asset = result.canceled ? null : result.assets[0];
  if (!asset) return null;
  return {
    uri: asset.uri,
    name: asset.fileName ?? `receipt-${Date.now()}.jpg`,
    mimeType: asset.mimeType ?? "image/jpeg",
  };
}

export class AttachmentPermissionError extends Error {
  constructor(readonly source: "camera" | "library") {
    super(`${source} permission denied`);
  }
}

/** The file's bytes (expo-file-system). */
export async function readFileBytes(uri: string): Promise<Uint8Array<ArrayBuffer>> {
  return new File(uri).bytes();
}

function hex(buffer: ArrayBuffer): string {
  return Array.from(new Uint8Array(buffer), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Upload one file; resolves with the documents-inbox document. */
export async function uploadAttachment(
  api: ApiClient,
  orgId: string,
  file: PickedFile,
  {
    readBytes = readFileBytes,
    fetchImpl = fetch,
  }: {
    readBytes?: (uri: string) => Promise<Uint8Array<ArrayBuffer>>;
    fetchImpl?: typeof fetch;
  } = {},
): Promise<{ id: string; name: string }> {
  const bytes = await readBytes(file.uri);
  const sha256 = hex(await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, bytes));
  const header = { "X-Numo9-Org": orgId };
  const session = await unwrap(
    api.POST("/api/v1/documents/upload-sessions", {
      params: { header },
      body: {
        filename: file.name,
        content_type: file.mimeType,
        size: bytes.byteLength,
        sha256,
        idempotency_key: Crypto.randomUUID(),
      },
    }),
  );
  for (const part of session.parts) {
    if (part.done || !part.url) continue;
    const start = (part.number - 1) * session.part_size;
    const response = await fetchImpl(part.url, {
      method: "PUT",
      headers: { "Content-Type": file.mimeType },
      body: bytes.slice(start, start + part.size),
    });
    if (!response.ok) throw new Error(`Upload of part ${part.number} failed (${response.status})`);
  }
  const done = await unwrap(
    api.POST("/api/v1/documents/upload-sessions/{public_id}/complete", {
      params: { header, path: { public_id: session.id } },
    }),
  );
  if (!done.document) throw new Error("The upload finished without a document");
  return { id: done.document.id, name: done.document.name };
}

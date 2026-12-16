// Y-03-T11: an attachment to a leave request (a doctor's note…) — picked on the phone, uploaded as
// your own document (POST /api/v1/o/{org}/me/uploads → the presigned storage form →
// …/me/uploads/{id}/finalize, the M-06 self-service upload), then sent with the request by id.
// Tests replace the picker and the storage upload with setAttachmentDevice().
import * as DocumentPicker from "expo-document-picker";

import { unwrap, type ApiClient } from "@/api";

export interface PickedFile {
  uri: string;
  name: string;
  size: number;
  mimeType: string;
}

export interface AttachmentDevice {
  pick(): Promise<PickedFile | null>;
  /** POST the presigned form with the file (storage, not the API). */
  send(url: string, fields: Record<string, string>, file: PickedFile): Promise<void>;
}

export const expoAttachmentDevice: AttachmentDevice = {
  async pick() {
    const result = await DocumentPicker.getDocumentAsync({
      type: ["application/pdf", "image/*"],
      copyToCacheDirectory: true,
      multiple: false,
    });
    const asset = result.canceled ? null : result.assets[0];
    if (!asset) return null;
    return {
      uri: asset.uri,
      name: asset.name,
      size: asset.size ?? 0,
      mimeType: asset.mimeType ?? "application/octet-stream",
    };
  },
  async send(url, fields, file) {
    const form = new FormData();
    for (const [key, value] of Object.entries(fields)) form.append(key, value);
    // React Native's FormData takes a { uri, name, type } file part.
    form.append("file", { uri: file.uri, name: file.name, type: file.mimeType } as unknown as Blob);
    const response = await fetch(url, { method: "POST", body: form });
    if (!response.ok) throw new Error(`upload ${response.status}`);
  },
};

let device: AttachmentDevice = expoAttachmentDevice;

export function attachmentDevice(): AttachmentDevice {
  return device;
}

/** Tests: replace the picker / storage upload (returns the previous one). */
export function setAttachmentDevice(next: AttachmentDevice): AttachmentDevice {
  const previous = device;
  device = next;
  return previous;
}

export interface UploadedDocument {
  id: string;
  name: string;
}

interface UploadStart {
  document: { id: string; name: string };
  upload: { url: string; fields: Record<string, string> };
}

/** Upload a picked file as your own document; resolves with its id. */
export async function uploadAttachment(
  api: ApiClient,
  org: string,
  file: PickedFile,
): Promise<UploadedDocument> {
  const started = (await unwrap(
    api.POST("/api/v1/o/{org}/me/uploads", {
      params: { path: { org } },
      body: { name: file.name, size: file.size },
    }),
  )) as unknown as UploadStart;
  await attachmentDevice().send(started.upload.url, started.upload.fields, file);
  const done = (await unwrap(
    api.POST("/api/v1/o/{org}/me/uploads/{public_id}/finalize", {
      params: { path: { org, public_id: started.document.id } },
    }),
  )) as unknown as { id: string; name: string };
  return { id: done.id ?? started.document.id, name: done.name ?? file.name };
}

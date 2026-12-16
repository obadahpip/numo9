// Y-02-T29…T33: the native side of capture behind one replaceable object, so screens, the queue
// handler and Jest share the same code paths:
//
//   captureServices().files.keep(uri, "receipt.jpg")   // device: expo-file-system
//   setCaptureServices({ files: fakeFiles })            // tests (reset with null)
//
// image  — expo-image-manipulator (crop, rotate, compress, hash thumbnail)
// files  — expo-file-system: the app's own capture folder (survives app kill and cache clean-up),
//          size, SHA-256, and the PUT of one upload part to its presigned URL (native upload task
//          with progress; a part of a larger file is first written to a temporary file)
// pdf    — expo-print: several photographed pages → one PDF (one receipt, one document)
// pick*  — expo-document-picker (Files / iCloud / Drive: PDFs and images), expo-image-picker
//          (photo library)
// scan   — the system document scanner of expo-camera (VisionKit / ML Kit): real edge detection
//          and auto-crop where the phone has it
import * as Crypto from "expo-crypto";
import { CameraView } from "expo-camera";
import * as DocumentPicker from "expo-document-picker";
import { Directory, File, Paths, UploadType } from "expo-file-system";
import * as ImagePicker from "expo-image-picker";
import * as Print from "expo-print";
import { Linking } from "react-native";

import { expoImageOps } from "./image/expoImageOps";
import type { ImageOps } from "./image/processImage";

export interface PickedFile {
  uri: string;
  name: string;
  mimeType: string;
  size: number | null;
  /** Images only. */
  width?: number;
  height?: number;
}

export interface PartRange {
  /** Byte offset of the part in the file. */
  offset: number;
  length: number;
  /** Presigned PUT URL. */
  url: string;
  /** Whole size of the file (a single part covering it is sent as is). */
  fileSize: number;
}

/** A part's PUT was refused; `expired` → read the session again for fresh URLs. */
export class PartUploadError extends Error {
  readonly status: number;
  constructor(status: number) {
    super(`part upload failed (${status})`);
    this.name = "PartUploadError";
    this.status = status;
  }
  get expired(): boolean {
    return this.status === 403;
  }
}

export interface CaptureFiles {
  /** Copy into the app's capture folder; returns the kept file and its size. */
  keep(uri: string, name: string): Promise<{ uri: string; size: number }>;
  exists(uri: string): boolean;
  /** Name and content type the system knows for a file (content:// URIs carry no extension). */
  describe(uri: string): { name: string | null; mimeType: string | null };
  size(uri: string): Promise<number>;
  /** Lower-case hex SHA-256 of the whole file. */
  sha256(uri: string): Promise<string>;
  readBase64(uri: string): Promise<string>;
  remove(uri: string): void;
  /** Delete every kept capture (sign-out). */
  purge(): void;
  /** PUT bytes [offset, offset + length) of the file; `onProgress(sentOfThisPart)`. */
  putPart(uri: string, part: PartRange, onProgress: (sent: number) => void): Promise<void>;
}

export interface CaptureServices {
  image: ImageOps;
  files: CaptureFiles;
  /** Photographed pages (JPEG) → one PDF file (uri in the cache). */
  pagesToPdf(pages: readonly { uri: string; width: number; height: number }[]): Promise<string>;
  pickDocuments(): Promise<PickedFile[] | null>;
  pickImages(): Promise<PickedFile[] | null>;
  /** The system document scanner, when the phone has one (page image URIs; null = cancelled). */
  scanner: { available: boolean; scan(): Promise<string[] | null> };
  openSettings(): void;
  now(): number;
}

const CAPTURE_FOLDER = "captures";

function hex(buffer: ArrayBuffer): string {
  return Array.from(new Uint8Array(buffer), (b) => b.toString(16).padStart(2, "0")).join("");
}

function safeName(name: string): string {
  const cleaned = name.replace(/[^\w.\- ]+/g, "_").trim() || "capture";
  return cleaned.slice(-80);
}

const expoFiles: CaptureFiles = {
  async keep(uri, name) {
    const folder = new Directory(Paths.document, CAPTURE_FOLDER);
    if (!folder.exists) folder.create({ intermediates: true });
    const target = new File(folder, `${Crypto.randomUUID()}-${safeName(name)}`);
    await new File(uri).copy(target);
    return { uri: target.uri, size: target.size };
  },
  exists(uri) {
    try {
      return new File(uri).exists;
    } catch {
      return false;
    }
  },
  describe(uri) {
    try {
      const file = new File(uri);
      return { name: file.name || null, mimeType: file.type || null };
    } catch {
      return { name: null, mimeType: null };
    }
  },
  async size(uri) {
    return new File(uri).size;
  },
  async sha256(uri) {
    const bytes = await new File(uri).bytes();
    return hex(await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA256, bytes));
  },
  async readBase64(uri) {
    return new File(uri).base64();
  },
  remove(uri) {
    try {
      const file = new File(uri);
      if (file.exists) file.delete();
    } catch {
      // already gone
    }
  },
  purge() {
    try {
      const folder = new Directory(Paths.document, CAPTURE_FOLDER);
      if (folder.exists) folder.delete();
    } catch {
      // nothing kept
    }
  },
  async putPart(uri, part, onProgress) {
    let source = new File(uri);
    let temporary: File | null = null;
    if (part.offset !== 0 || part.length !== part.fileSize) {
      const handle = source.open();
      try {
        handle.offset = part.offset;
        const bytes = await handle.readBytes(part.length);
        temporary = new File(Paths.cache, `part-${Crypto.randomUUID()}`);
        temporary.write(bytes);
      } finally {
        handle.close();
      }
      source = temporary;
    }
    try {
      const result = await source.upload(part.url, {
        httpMethod: "PUT",
        uploadType: UploadType.BINARY_CONTENT,
        onProgress: ({ bytesSent }) => onProgress(Math.min(bytesSent, part.length)),
      });
      if (result.status < 200 || result.status >= 300) throw new PartUploadError(result.status);
      onProgress(part.length);
    } finally {
      if (temporary?.exists) temporary.delete();
    }
  },
};

function pageHtml(base64: string): string {
  return `<div style="page-break-after:always;display:flex;align-items:center;justify-content:center;height:100vh"><img style="max-width:100%;max-height:100%" src="data:image/jpeg;base64,${base64}"/></div>`;
}

async function pagesToPdf(pages: readonly { uri: string }[]) {
  const bodies = await Promise.all(
    pages.map(async (page) => pageHtml(await expoFiles.readBase64(page.uri))),
  );
  const html = `<html><head><meta charset="utf-8"><style>@page{margin:0}body{margin:0}</style></head><body>${bodies.join("")}</body></html>`;
  const { uri } = await Print.printToFileAsync({ html, width: 612, height: 792 });
  return uri;
}

function toPicked(asset: {
  uri: string;
  name?: string | null;
  fileName?: string | null;
  mimeType?: string | null;
  size?: number | null;
  fileSize?: number | null;
  width?: number;
  height?: number;
}): PickedFile {
  const name = asset.name ?? asset.fileName ?? asset.uri.split("/").pop() ?? "document";
  return {
    uri: asset.uri,
    name,
    mimeType: asset.mimeType ?? mimeFromName(name),
    size: asset.size ?? asset.fileSize ?? null,
    ...(asset.width ? { width: asset.width } : {}),
    ...(asset.height ? { height: asset.height } : {}),
  };
}

/** A content type from the extension (the pickers sometimes give none). */
export function mimeFromName(name: string): string {
  const ext = name.toLowerCase().split(".").pop() ?? "";
  return (
    {
      pdf: "application/pdf",
      jpg: "image/jpeg",
      jpeg: "image/jpeg",
      png: "image/png",
      heic: "image/heic",
      heif: "image/heif",
      tif: "image/tiff",
      tiff: "image/tiff",
      webp: "image/webp",
    }[ext] ?? "application/octet-stream"
  );
}

export const DEVICE_CAPTURE_SERVICES: CaptureServices = {
  image: expoImageOps,
  files: expoFiles,
  pagesToPdf,
  async pickDocuments() {
    const result = await DocumentPicker.getDocumentAsync({
      type: ["application/pdf", "image/*"],
      multiple: true,
      copyToCacheDirectory: true,
    });
    return result.canceled ? null : result.assets.map(toPicked);
  },
  async pickImages() {
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      allowsMultipleSelection: true,
      selectionLimit: 10,
      quality: 1,
    });
    return result.canceled ? null : result.assets.map(toPicked);
  },
  scanner: {
    get available() {
      try {
        return CameraView.isDocumentScannerAvailable === true;
      } catch {
        return false;
      }
    },
    async scan() {
      const result = await CameraView.scanDocumentAsync({ quality: 1 });
      return result ? result.pages : null;
    },
  },
  openSettings() {
    void Linking.openSettings();
  },
  now: () => Date.now(),
};

let current: CaptureServices = DEVICE_CAPTURE_SERVICES;

export function captureServices(): CaptureServices {
  return current;
}

/** Tests: replace some services (null → the device ones again). */
export function setCaptureServices(overrides: Partial<CaptureServices> | null): void {
  current = overrides ? { ...DEVICE_CAPTURE_SERVICES, ...overrides } : DEVICE_CAPTURE_SERVICES;
}

// Y-02-T31: picked or shared files → captures to queue. PDFs go as they are; photos get the same
// processing as the camera's (≤ 2 MB JPEG + perceptual hash for the duplicate guard). Anything
// else is refused (the E-05 reader takes PDFs and images).
import { processImage } from "./image/processImage";
import type { CaptureFileInput } from "./queueCapture";
import { captureServices, mimeFromName, type PickedFile } from "./services";
import type { CaptureSource } from "./upload/captureUpload";
import type { PendingCapture } from "./useCaptureSubmit";

export function isReadable(mimeType: string): boolean {
  return mimeType === "application/pdf" || mimeType.startsWith("image/");
}

function jpegName(name: string): string {
  const base = name.replace(/\.[^.]+$/, "") || "Receipt";
  return `${base}.jpg`;
}

export interface PreparedImport {
  ready: PendingCapture[];
  /** Names of files of another type. */
  refused: string[];
}

export async function prepareImports(
  picked: readonly PickedFile[],
  source: CaptureSource,
): Promise<PreparedImport> {
  const services = captureServices();
  const ready: PendingCapture[] = [];
  const refused: string[] = [];
  for (const item of picked) {
    const mimeType = item.mimeType || mimeFromName(item.name);
    if (!isReadable(mimeType)) {
      refused.push(item.name);
      continue;
    }
    if (mimeType === "application/pdf") {
      const file: CaptureFileInput = { uri: item.uri, name: item.name, mimeType };
      ready.push({ file, hash: null, pages: 1, source });
      continue;
    }
    const page = await processImage(
      { uri: item.uri, width: item.width ?? 0, height: item.height ?? 0 },
      {},
      services.image,
    );
    ready.push({
      file: { uri: page.uri, name: jpegName(item.name), mimeType: "image/jpeg" },
      hash: page.hash,
      pages: 1,
      source,
    });
  }
  return { ready, refused };
}

/** A file handed to the app by the system ("Open in Numo9", Android "Open with"). */
export function sharedFile(
  uri: string,
  known: { name: string | null; mimeType: string | null } = { name: null, mimeType: null },
): PickedFile {
  const decoded = (() => {
    try {
      return decodeURIComponent(uri);
    } catch {
      return uri;
    }
  })();
  const fileName = known.name || decoded.split(/[/\\]/).pop()?.split("?")[0] || "document";
  const fromName = mimeFromName(fileName);
  const mimeType =
    fromName !== "application/octet-stream" ? fromName : (known.mimeType ?? fromName);
  // The server checks the type by the name too: give a name without one its extension.
  const extension = EXTENSIONS[mimeType];
  const named =
    extension && !/\.[a-z0-9]{2,5}$/i.test(fileName) ? `${fileName}.${extension}` : fileName;
  return { uri, name: named, mimeType, size: null };
}

const EXTENSIONS: Record<string, string> = {
  "application/pdf": "pdf",
  "image/jpeg": "jpg",
  "image/png": "png",
  "image/heic": "heic",
  "image/heif": "heif",
  "image/tiff": "tiff",
  "image/webp": "webp",
};

// Y-02-T25: open a document attached to a bill or a claim. Images are shown in the app (zoom);
// a PDF is downloaded from its 5-minute signed URL into the app's cache and handed to the system
// (share sheet: open in Files / Books / Acrobat, save to the phone, send) — ADR-0024: "download
// for offline" = save the file on the device / share sheet. Jest mocks this module.
import { File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";

export type DocumentKind = "image" | "pdf" | "other";

const IMAGE = /\.(jpe?g|png|gif|heic|heif|webp)$/i;

/** What the viewer does with a document: by its MIME type, else its file name. */
export function documentKind(mime: string | null | undefined, name = ""): DocumentKind {
  const type = (mime ?? "").toLowerCase();
  if (type.startsWith("image/")) return "image";
  if (type === "application/pdf") return "pdf";
  if (!type || type === "application/octet-stream") {
    if (IMAGE.test(name)) return "image";
    if (/\.pdf$/i.test(name)) return "pdf";
  }
  return "other";
}

/** A file name safe for the cache directory (the original's extension kept). */
export function cacheName(id: string, name: string): string {
  const extension = /\.[a-z0-9]{1,5}$/i.exec(name)?.[0] ?? ".pdf";
  return `numo9-${id.replace(/[^a-z0-9-]/gi, "")}${extension.toLowerCase()}`;
}

/** Download the signed URL into the cache and open the share sheet; false if sharing is off. */
export async function downloadAndShare(
  url: string,
  { id, name, mime }: { id: string; name: string; mime: string },
): Promise<boolean> {
  const target = new File(Paths.cache, cacheName(id, name));
  const file = await File.downloadFileAsync(url, target, { idempotent: true });
  if (!(await Sharing.isAvailableAsync())) return false;
  await Sharing.shareAsync(file.uri, {
    mimeType: mime || "application/pdf",
    UTI: mime === "application/pdf" || !mime ? "com.adobe.pdf" : undefined,
    dialogTitle: name,
  });
  return true;
}

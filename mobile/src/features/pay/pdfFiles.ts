// Y-03-T07 / T09: pay stub and slip PDFs on the phone (ADR-0024: "download for offline" = save
// the file on the device / share sheet). The signed URL (5 minutes) is fetched just before the
// download; the file is kept in the app's documents folder, per organisation, so it opens and
// shares later without a connection. Tests replace the device layer with setPdfDevice().
import { Directory, File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";

export interface PdfDevice {
  /** The saved copy's local URI, or null when it isn't on the phone. */
  savedUri(org: string, name: string): string | null;
  /** Download `url` into the organisation's folder as `name`; resolves with the local URI. */
  download(url: string, org: string, name: string): Promise<string>;
  /** The system share sheet for a local file. */
  share(uri: string, title: string): Promise<void>;
  /** Open a local file with the system viewer (Quick Look / an installed PDF app). */
  open(uri: string): Promise<void>;
}

const FOLDER = "numo9-documents";

function folder(org: string): Directory {
  return new Directory(Paths.document, FOLDER, org);
}

export const expoPdfDevice: PdfDevice = {
  savedUri(org, name) {
    const file = new File(folder(org), name);
    return file.exists ? file.uri : null;
  },
  async download(url, org, name) {
    const dir = folder(org);
    if (!dir.exists) dir.create({ intermediates: true, idempotent: true });
    const target = new File(dir, name);
    if (target.exists) target.delete();
    const saved = await File.downloadFileAsync(url, target);
    return saved.uri;
  },
  async share(uri, title) {
    await Sharing.shareAsync(uri, {
      mimeType: "application/pdf",
      UTI: "com.adobe.pdf",
      dialogTitle: title,
    });
  },
  async open(uri) {
    await new File(uri).preview();
  },
};

let device: PdfDevice = expoPdfDevice;

export function pdfDevice(): PdfDevice {
  return device;
}

/** Tests: replace the device layer (returns the previous one). */
export function setPdfDevice(next: PdfDevice): PdfDevice {
  const previous = device;
  device = next;
  return previous;
}

/** A file name that is safe on every platform and unique per document version. */
export function pdfFileName(
  kind: "pay-stub" | "slip",
  id: string,
  version?: number | null,
): string {
  const safe = id.replace(/[^A-Za-z0-9-]/g, "");
  return `${kind}-${safe}${version ? `-v${version}` : ""}.pdf`;
}

// Y-02-T13/T19/T20: the phone features the invoice screens use, behind one small module so the
// screens stay testable (tests `jest.mock("@/features/sales/invoices/device")`) and the native
// calls live in one place:
//
// - copy text (expo-clipboard) — the invoice number (long press), the pay link;
// - share a link (React Native's Share sheet) — the pay link;
// - the invoice PDF saved on the device (ADR-0024: "offline" = a saved file, never an offline
//   app): expo-file-system's document directory `invoices/<invoice>-r<revision>.pdf`, opened with
//   the system viewer (File.preview: Quick Look on iOS, the PDF app on Android) and shared with
//   expo-sharing.
import * as Clipboard from "expo-clipboard";
import { Directory, File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { Share } from "react-native";

export const PDF_MIME = "application/pdf";

export async function copyText(text: string): Promise<void> {
  await Clipboard.setStringAsync(text);
}

export async function shareLink(url: string, message: string): Promise<void> {
  // iOS shares `url` as a link; Android shares `message` (which carries the URL).
  await Share.share({ url, message });
}

export interface SavedPdf {
  uri: string;
  name: string;
  /** Epoch milliseconds the file was written (null when the platform doesn't say). */
  savedAt: number | null;
}

function pdfDirectory(): Directory {
  return new Directory(Paths.document, "invoices");
}

/** The file name of an invoice revision's PDF ("<invoice id>-r<revision>.pdf"). */
export function pdfFileName(invoiceId: string, revision: number | null): string {
  return `${invoiceId}-r${revision ?? 0}.pdf`;
}

/** The PDF already saved for this revision, or null. */
export function savedPdf(invoiceId: string, revision: number | null): SavedPdf | null {
  const name = pdfFileName(invoiceId, revision);
  const file = new File(pdfDirectory(), name);
  if (!file.exists) return null;
  return { uri: file.uri, name, savedAt: file.modificationTime ?? null };
}

/** Write the PDF's bytes on the device (replacing an older copy of the same revision). */
export async function savePdf(
  invoiceId: string,
  revision: number | null,
  bytes: ArrayBuffer,
): Promise<SavedPdf> {
  const directory = pdfDirectory();
  if (!directory.exists) directory.create({ intermediates: true, idempotent: true });
  const name = pdfFileName(invoiceId, revision);
  const file = new File(directory, name);
  if (!file.exists) file.create({ overwrite: true });
  await file.write(new Uint8Array(bytes));
  return { uri: file.uri, name, savedAt: Date.now() };
}

/** Open the saved PDF in the system viewer. */
export async function openPdf(saved: SavedPdf, title: string): Promise<void> {
  await File.preview(new File(saved.uri), { title, mimeType: PDF_MIME });
}

/** The share sheet for the saved PDF (mail, Files, AirDrop…). */
export async function sharePdf(saved: SavedPdf, title: string): Promise<void> {
  await Sharing.shareAsync(saved.uri, {
    mimeType: PDF_MIME,
    UTI: "com.adobe.pdf",
    dialogTitle: title,
  });
}

/** Y-02-T23: a customer's statement PDF, saved under `statements/` to share it. */
export async function saveStatementPdf(
  contactId: string,
  asOf: string,
  bytes: ArrayBuffer,
): Promise<SavedPdf> {
  const directory = new Directory(Paths.document, "statements");
  if (!directory.exists) directory.create({ intermediates: true, idempotent: true });
  const name = `statement-${contactId}-${asOf}.pdf`;
  const file = new File(directory, name);
  if (!file.exists) file.create({ overwrite: true });
  await file.write(new Uint8Array(bytes));
  return { uri: file.uri, name, savedAt: Date.now() };
}

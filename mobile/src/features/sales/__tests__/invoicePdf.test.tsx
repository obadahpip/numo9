// Y-02-T19 — the invoice PDF: More › View PDF downloads the current revision's PDF from the
// backend endpoint (stamped, ?revision for a superseded one), saves it on the phone, opens it in
// the system viewer and shares it; a saved copy opens with no connection; saving needs one
// (device module mocked: real PDF rendering is a device check).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { INVOICE_IDS, invoiceEndpoints } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline } from "@/test/net";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("@/features/sales/invoices/device", () => {
  const files = new Map<string, { uri: string; name: string; savedAt: number | null }>();
  return {
    __files: files,
    copyText: jest.fn(async () => undefined),
    shareLink: jest.fn(async () => undefined),
    pdfFileName: (id: string, revision: number | null) => `${id}-r${revision ?? 0}.pdf`,
    savedPdf: jest.fn(
      (id: string, revision: number | null) => files.get(`${id}-r${revision ?? 0}.pdf`) ?? null,
    ),
    savePdf: jest.fn(async (id: string, revision: number | null, bytes: ArrayBuffer) => {
      const name = `${id}-r${revision ?? 0}.pdf`;
      const saved = {
        uri: `file:///docs/invoices/${name}`,
        name,
        savedAt: Date.now(),
        size: bytes.byteLength,
      };
      files.set(name, saved);
      return saved;
    }),
    openPdf: jest.fn(async () => undefined),
    sharePdf: jest.fn(async () => undefined),
    PDF_MIME: "application/pdf",
  };
});

interface DeviceMock {
  __files: Map<string, unknown>;
  savePdf: jest.Mock;
  openPdf: jest.Mock;
  sharePdf: jest.Mock;
}
const device = jest.requireMock<DeviceMock>("@/features/sales/invoices/device");
const birch = organisation();
const SLOW = { timeout: 5000 };
jest.setTimeout(30_000);
const PDF = new TextEncoder().encode("%PDF-1.7 revision stamp").buffer;

beforeEach(() => {
  resetMockMMKV();
  jest.clearAllMocks();
  device.__files.clear();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

function pdfEndpoint(requests: string[]) {
  return http.get(apiUrl("/api/v1/o/:org/invoices/:id/pdf"), ({ request }) => {
    requests.push(new URL(request.url).search);
    return new HttpResponse(PDF, { headers: { "Content-Type": "application/pdf" } });
  });
}

test("More › View PDF: save the current revision's PDF, open it, share it", async () => {
  const requests: string[] = [];
  server.use(pdfEndpoint(requests), ...invoiceEndpoints());
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.revised}` });
  await fireEvent.press(await screen.findByTestId("action-more", {}, SLOW));
  await fireEvent.press(await screen.findByTestId("more-pdf"));
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.revised}/pdf`));
  const card = await screen.findByTestId("pdf-card", {}, SLOW);
  expect(within(card).getByText("PDF of 101-1")).toBeTruthy();
  expect(
    within(card).getByText("Revision 1 of invoice 101: the PDF is stamped with it"),
  ).toBeTruthy();

  await fireEvent.press(screen.getByTestId("pdf-download"));
  await waitFor(() => expect(device.savePdf).toHaveBeenCalledTimes(1));
  const [id, revision, bytes] = device.savePdf.mock.calls[0] as [string, number, ArrayBuffer];
  expect([id, revision, bytes.byteLength]).toEqual([INVOICE_IDS.revised, 1, PDF.byteLength]);
  expect(requests).toEqual([""]); // the current revision: no ?revision
  expect(await screen.findByTestId("pdf-saved")).toBeTruthy();

  await fireEvent.press(screen.getByTestId("pdf-open"));
  expect(device.openPdf).toHaveBeenCalledWith(
    expect.objectContaining({ name: `${INVOICE_IDS.revised}-r1.pdf` }),
    "PDF of 101-1",
  );
  await fireEvent.press(screen.getByTestId("pdf-share"));
  expect(device.sharePdf).toHaveBeenCalledWith(
    expect.objectContaining({ uri: `file:///docs/invoices/${INVOICE_IDS.revised}-r1.pdf` }),
    "PDF of 101-1",
  );
});

test("a saved PDF opens offline; saving again needs a connection", async () => {
  const requests: string[] = [];
  server.use(pdfEndpoint(requests), ...invoiceEndpoints());
  device.__files.set(`${INVOICE_IDS.revised}-r1.pdf`, {
    uri: `file:///docs/invoices/${INVOICE_IDS.revised}-r1.pdf`,
    name: `${INVOICE_IDS.revised}-r1.pdf`,
    savedAt: Date.now() - 60_000,
  });
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.revised}/pdf` });
  await screen.findByTestId("pdf-open", {}, SLOW);
  await goOnline(false);
  try {
    await fireEvent.press(screen.getByTestId("pdf-open"));
    expect(device.openPdf).toHaveBeenCalledTimes(1);
    await fireEvent.press(screen.getByTestId("pdf-download"));
    expect(device.savePdf).not.toHaveBeenCalled();
    expect(screen.getByTestId("pdf-download").props.accessibilityHint).toBe("Needs connection");
    expect(requests).toEqual([]);
  } finally {
    await goOnline(true); // before unmount: the query layer's online listener goes with it
  }
});

test("a superseded revision's PDF is asked with ?revision and marked Superseded", async () => {
  const requests: string[] = [];
  server.use(pdfEndpoint(requests), ...invoiceEndpoints());
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.revised}/revisions/0` });
  await fireEvent.press(await screen.findByTestId("superseded-pdf", {}, SLOW));
  const card = await screen.findByTestId("pdf-card", {}, SLOW);
  expect(await within(card).findByText("PDF of 101")).toBeTruthy();
  expect(
    within(card).getByText("Superseded revision: the PDF is watermarked “Superseded”."),
  ).toBeTruthy();
  await fireEvent.press(screen.getByTestId("pdf-download"));
  await waitFor(() => expect(device.savePdf).toHaveBeenCalled());
  expect(requests).toEqual(["?revision=0"]);
  expect((device.savePdf.mock.calls[0] as unknown[])[1]).toBe(0);
});

test("a failed download says so", async () => {
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/pdf"), () =>
      HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 503 }),
    ),
    ...invoiceEndpoints(),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.revised}/pdf` });
  await fireEvent.press(await screen.findByTestId("pdf-download", {}, SLOW));
  expect(await screen.findByTestId("pdf-failed", {}, SLOW)).toBeTruthy();
  expect(device.savePdf).not.toHaveBeenCalled();
});

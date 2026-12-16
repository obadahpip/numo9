// Y-02-T20 — the pay link share sheet: the invoice's chain pay link (one URL for 101, 101-1…; the
// pay page charges the current revision — backend tests/test_payments_chain_link.py) as a QR
// code, Copy and Share; "Stripe not connected"; revoked → Create pay link; paid → none (RNTL + MSW,
// device module mocked).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import { Linking } from "react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { INVOICE_IDS, invoiceEndpoints, onlinePayments } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("@/features/sales/invoices/device", () => ({
  copyText: jest.fn(async () => undefined),
  shareLink: jest.fn(async () => undefined),
  savedPdf: jest.fn(() => null),
  savePdf: jest.fn(),
  openPdf: jest.fn(async () => undefined),
  sharePdf: jest.fn(async () => undefined),
  pdfFileName: (id: string) => `${id}.pdf`,
  PDF_MIME: "application/pdf",
}));

const device = jest.requireMock<{ copyText: jest.Mock; shareLink: jest.Mock }>(
  "@/features/sales/invoices/device",
);
const birch = organisation();
const SLOW = { timeout: 5000 };
jest.setTimeout(30_000);
const URL_101 = "https://app.numo9.ca/pay/chain-token-abc";

beforeEach(() => {
  resetMockMMKV();
  jest.clearAllMocks();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

async function openSheet() {
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${INVOICE_IDS.revised}` });
  await fireEvent.press(await screen.findByTestId("action-pay-link", {}, SLOW));
  return screen.findByTestId("paylink-sheet");
}

test("101-1: the chain link (current revision) as QR, Copy and Share", async () => {
  server.use(...invoiceEndpoints({ online: onlinePayments({ url: URL_101, views: 2 }) }));
  const sheet = await openSheet();
  const active = await within(sheet).findByTestId("paylink-active", {}, SLOW);
  expect(
    within(active).getByText(
      "The link always opens the current revision of invoice 101-1, even after an edit.",
    ),
  ).toBeTruthy();
  expect(within(active).getByTestId("paylink-url").props.children).toBe(URL_101);
  expect(within(active).getByLabelText("QR code to pay invoice 101-1")).toBeTruthy();
  expect(within(active).getByText("Opened 2 times")).toBeTruthy();

  await fireEvent.press(within(active).getByTestId("paylink-copy"));
  await waitFor(() => expect(device.copyText).toHaveBeenCalledWith(URL_101));
  expect(await screen.findByText("Pay link copied")).toBeTruthy();
  await fireEvent.press(within(active).getByTestId("paylink-share"));
  expect(device.shareLink).toHaveBeenCalledWith(URL_101, `Pay invoice 101-1 online: ${URL_101}`);
});

test("Stripe not connected: no link, set up on the web", async () => {
  server.use(
    ...invoiceEndpoints({ online: onlinePayments({ status: "unavailable", url: null }, false) }),
  );
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  const sheet = await openSheet();
  const state = await within(sheet).findByTestId("paylink-not-connected", {}, SLOW);
  expect(within(state).getByText("Online payments aren't set up")).toBeTruthy();
  await fireEvent.press(within(state).getByText("Set up on the web"));
  expect(open).toHaveBeenCalledWith(
    expect.stringMatching(new RegExp(`/o/${birch.id}/settings/payments$`)),
  );
  expect(within(sheet).queryByTestId("paylink-copy")).toBeNull();
  open.mockRestore();
});

test("a revoked link: Create pay link issues the chain link again", async () => {
  let revoked = true;
  const created: string[] = [];
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/online-payments"), () =>
      HttpResponse.json(
        revoked ? onlinePayments({ status: "revoked", url: null }) : onlinePayments(),
      ),
    ),
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/online-payments/links/chain"), ({ params }) => {
      created.push(String(params.id));
      revoked = false;
      return HttpResponse.json(onlinePayments({ url: URL_101 }));
    }),
    ...invoiceEndpoints(),
  );
  const sheet = await openSheet();
  const state = await within(sheet).findByTestId("paylink-revoked", {}, SLOW);
  await fireEvent.press(within(state).getByText("Create pay link"));
  expect(await within(sheet).findByTestId("paylink-active", {}, SLOW)).toBeTruthy();
  expect(created).toEqual([INVOICE_IDS.revised]);
});

test("paid: nothing to share", async () => {
  server.use(...invoiceEndpoints({ online: onlinePayments({ status: "paid", url: null }) }));
  const sheet = await openSheet();
  expect(await within(sheet).findByTestId("paylink-paid", {}, SLOW)).toBeTruthy();
  expect(
    within(sheet).getByText("Nothing is owing on this invoice: there's no pay link to share."),
  ).toBeTruthy();
});

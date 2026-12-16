// Y-02-T51 (integration) — the push-invalidation key convention (PUSH_INVALIDATIONS) matches the
// query keys the REAL screens use: the app is rendered through its routes (PushRuntime mounted),
// a push arrives in the foreground, and the screen's own request goes out again — no pull to
// refresh, no remount. Covers the invoice detail and the Sales list (invoice.revised,
// payment.received), the Approvals tab (bill.approved) and the owner Home + Needs-you
// (payment.received, bill.approved).
import { act, screen, waitFor } from "@testing-library/react-native";
import { router } from "expo-router";

import { resetHandledPushes } from "@/push";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { approvalsEndpoints, billRow } from "@/test/approvals";
import { homeEndpoint, needsYouEndpoint, SECTIONS } from "@/test/fixtures/home";
import {
  INVOICE_IDS,
  invoiceDetail,
  invoiceEndpoints,
  invoiceListEndpoint,
  type ListRequest,
} from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { receivePush } from "@/test/push";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("@/features/sales/invoices/device", () => ({
  copyText: jest.fn(async () => undefined),
  shareLink: jest.fn(async () => undefined),
  savedPdf: jest.fn(() => null),
  savePdf: jest.fn(),
  openPdf: jest.fn(async () => undefined),
  sharePdf: jest.fn(async () => undefined),
  pdfFileName: (id: string, revision: number | null) => `${id}-r${revision ?? 0}.pdf`,
  PDF_MIME: "application/pdf",
}));

const birch = organisation();
const SLOW = { timeout: 5000 };
jest.setTimeout(60_000);

beforeEach(() => {
  resetMockMMKV();
  resetHandledPushes();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

const push = (event: string, tag: string) =>
  receivePush({ title: "Numo9", data: { event, organisation: birch.id, tag } });

async function open(initialUrl: string) {
  const { session } = await signedInSession();
  return renderApp({ session, initialUrl });
}

test.each(["invoice.revised", "payment.received"])(
  "%s: the invoice detail screen refetches and shows the new revision",
  async (event) => {
    let number = "101-1";
    let detailCalls = 0;
    server.use(
      ...invoiceEndpoints({
        detail: () => {
          detailCalls += 1;
          return invoiceDetail({ number_display: number, revision: Number(number.split("-")[1]) });
        },
      }),
    );
    await open(`/invoices/${INVOICE_IDS.revised}`);
    expect(await screen.findByText("Invoice 101-1", {}, SLOW)).toBeTruthy();
    const before = detailCalls;
    number = "101-2";
    await push(event, `detail-${event}`);
    await waitFor(() => expect(detailCalls).toBeGreaterThan(before), SLOW);
    expect(await screen.findByText("Invoice 101-2", {}, SLOW)).toBeTruthy();
  },
);

test.each(["invoice.revised", "payment.received"])(
  "%s: the Sales tab's invoice list refetches",
  async (event) => {
    const requests: ListRequest[] = [];
    server.use(invoiceListEndpoint({ requests }));
    await open("/sales");
    expect(await screen.findByTestId(`invoice-row-${INVOICE_IDS.revised}`, {}, SLOW)).toBeTruthy();
    const before = requests.length;
    await push(event, `list-${event}`);
    await waitFor(() => expect(requests.length).toBeGreaterThan(before), SLOW);
  },
);

test("bill.approved: the Approvals tab refetches its inbox; an unrelated event doesn't", async () => {
  const api = approvalsEndpoints({ bills: [billRow()] });
  server.use(...api.handlers);
  await open("/approvals");
  const inbox = () => api.calls.filter((call) => call.startsWith("GET approvals")).length;
  await waitFor(() => expect(inbox()).toBe(1), SLOW);
  await push("leave.request_approved", "approvals-unrelated");
  await new Promise((resolve) => setTimeout(resolve, 100));
  expect(inbox()).toBe(1);
  await push("bill.approved", "approvals-1");
  await waitFor(() => expect(inbox()).toBe(2), SLOW);
});

test.each(["payment.received", "bill.approved", "invoice.revised"])(
  "%s: the owner Home and the Needs-you screen refetch",
  async (event) => {
    const home: string[] = [];
    const needsYou: string[] = [];
    server.use(homeEndpoint(birch.id, SECTIONS, home), needsYouEndpoint(undefined, needsYou));
    await open("/home");
    await screen.findByTestId("bank-card", {}, SLOW);
    const homeBefore = home.length;
    await push(event, `home-${event}`);
    await waitFor(() => expect(home.length).toBeGreaterThan(homeBefore), SLOW);

    await act(async () => {
      router.push("/needs-you");
    });
    await waitFor(() => expect(needsYou.length).toBeGreaterThan(0), SLOW);
    const needsBefore = needsYou.length;
    await push(event, `needs-you-${event}`);
    await waitFor(() => expect(needsYou.length).toBeGreaterThan(needsBefore), SLOW);
  },
);

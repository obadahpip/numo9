// Y-02-T25 / T26 / T27 — the bill detail (attachment viewer: image zoom, PDF download + share;
// lines, tax, PO/GRN match, duplicates, history), its approve sheet online-only, and the
// expense-claim detail with its receipt and the submitter's own claim (RNTL + MSW, real routes).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  BILL_IDS,
  CLAIM_IDS,
  DOC_IDS,
  approvalsEndpoints,
  attachment,
  billDetail,
  billRow,
  claimDetail,
  claimRow,
  type ApprovalsEndpointsOptions,
} from "@/test/approvals";
import { resetMockMMKV } from "@/test/mmkv";
import { goOnline } from "@/test/net";
import { server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const mockShare = jest.fn(async (_url: string, _doc: unknown) => true);
jest.mock("@/features/approvals/files", () => ({
  ...jest.requireActual<object>("@/features/approvals/files"),
  downloadAndShare: (url: string, doc: unknown) => mockShare(url, doc),
}));
jest.mock("@/push", () => ({
  ...jest.requireActual<object>("@/push"),
  requestPushPermissionAfter: jest.fn(async () => "skipped"),
}));

// Whole-app renders on two shared cores: the first one compiles every route.
jest.setTimeout(30_000);

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  mockShare.mockClear();
});

async function open(url: string, options: ApprovalsEndpointsOptions = {}) {
  const api = approvalsEndpoints(options);
  server.use(...shellEndpoints({ organisations: [organisation()] }), ...api.handlers);
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: url });
  await waitFor(() => expect(app.getPathname()).toBe(url));
  return { app, api };
}

const HISTORY = [
  {
    id: "e0000000-0000-4000-8000-000000000002",
    at: "2026-12-02T15:00:00Z",
    action: "purchases.bill.submitted",
    verb: "submitted",
    label: "Submitted",
    actor: "Cleo Clerk",
    reason: null,
  },
  {
    id: "e0000000-0000-4000-8000-000000000001",
    at: "2026-12-01T15:00:00Z",
    action: "purchases.bill.rejected",
    verb: "rejected",
    label: "Rejected",
    actor: "Avery Owner",
    reason: "Wrong supplier",
  },
];

test("Y-02-T25: the bill's lines, tax, totals, PO/GRN match, duplicates and history", async () => {
  const { api } = await open(`/bills/${BILL_IDS.within}`, {
    bills: [
      billRow({
        match: "amber",
        purchase_order: { id: "po-1", number: "PO-0012" },
        duplicates: 1,
      }),
    ],
    history: HISTORY,
  });
  expect(await screen.findByTestId("bill-detail")).toBeTruthy();
  const header = screen.getByTestId("bill-header");
  expect(within(header).getByText("Maple Lumber Ltd.")).toBeTruthy();
  expect(within(header).getByText("Awaiting approval")).toBeTruthy();
  expect(within(header).getByText("Dated 1 Dec 2026 · Due 31 Dec 2026")).toBeTruthy();

  const line = screen.getByTestId("bill-line-l-1");
  expect(within(line).getByText("2x4 studs")).toBeTruthy();
  expect(within(line).getByText("5100 Materials · 100 × $11.06 · HST ON")).toBeTruthy();
  const totals = screen.getByTestId("bill-totals");
  expect(within(screen.getByTestId("bill-tax")).getByText("$143.81")).toBeTruthy();
  expect(within(screen.getByTestId("bill-total")).getByText("$1,250.00")).toBeTruthy();
  expect(within(totals).queryByTestId("bill-holdback")).toBeNull();

  const match = await screen.findByTestId("bill-match-line-l-1");
  expect(within(match).getByText("Ordered 100 · Received 80 · Billed 100")).toBeTruthy();
  expect(within(match).getByText("Variance")).toBeTruthy();
  expect(screen.getByText("Purchase order PO-0012")).toBeTruthy();

  const approval = screen.getByTestId("bill-approval");
  expect(within(approval).getByText("PO PO-0012: variance")).toBeTruthy();
  expect(within(approval).getByText("Possible duplicate")).toBeTruthy();

  const history = await screen.findByTestId("history-e0000000-0000-4000-8000-000000000001");
  expect(within(history).getByText("Rejected — sent back to draft")).toBeTruthy();
  expect(within(history).getByText(/Reason: Wrong supplier/)).toBeTruthy();
  expect(api.calls).toContain(`GET attachments purchases.Bill ${BILL_IDS.within}`);
});

test("Y-02-T25: a photo opens full screen and zooms; a PDF is downloaded and shared", async () => {
  const { api } = await open(`/bills/${BILL_IDS.within}`, {
    attachments: [
      attachment(DOC_IDS.photo, "invoice-photo.jpg", "image/jpeg"),
      attachment(DOC_IDS.pdf, "ML-4410.pdf", "application/pdf"),
    ],
  });
  const photo = await screen.findByTestId(`attachment-${DOC_IDS.photo}`);
  expect(within(photo).getByText("Photo — tap to view and zoom")).toBeTruthy();
  await fireEvent.press(photo);
  const image = await screen.findByTestId("attachment-image");
  expect(api.calls).toContain(`GET url ${DOC_IDS.photo} download=false`);
  expect(image.props.accessibilityValue).toEqual({ text: "Zoom 100%" });
  // Double-tap (the screen reader's activate) zooms to 250 %, again back to 100 %.
  await fireEvent(image, "accessibilityAction", { nativeEvent: { actionName: "activate" } });
  expect(screen.getByTestId("attachment-image").props.accessibilityValue).toEqual({
    text: "Zoom 250%",
  });
  await fireEvent(image, "accessibilityAction", { nativeEvent: { actionName: "zoomIn" } });
  expect(screen.getByTestId("attachment-image").props.accessibilityValue).toEqual({
    text: "Zoom 300%",
  });
  await fireEvent(image, "accessibilityAction", { nativeEvent: { actionName: "activate" } });
  expect(screen.getByTestId("attachment-image").props.accessibilityValue).toEqual({
    text: "Zoom 100%",
  });
  await fireEvent.press(screen.getByTestId("attachment-viewer-close"));

  await fireEvent.press(screen.getByTestId(`attachment-${DOC_IDS.pdf}`));
  await waitFor(() => expect(mockShare).toHaveBeenCalledTimes(1));
  expect(api.calls).toContain(`GET url ${DOC_IDS.pdf} download=true`);
  expect(mockShare).toHaveBeenCalledWith(`https://files.numo9.test/${DOC_IDS.pdf}?sig=abc`, {
    id: DOC_IDS.pdf,
    name: "ML-4410.pdf",
    mime: "application/pdf",
  });
});

test("Y-02-T26: offline, Approve says it needs a connection and nothing is sent", async () => {
  const { api } = await open(`/bills/${BILL_IDS.within}`);
  const approve = await screen.findByTestId("bill-approve");
  await goOnline(false);
  expect(await screen.findByTestId("bill-offline")).toBeTruthy();
  expect(
    screen.getByText(
      "Approving needs a connection so everyone sees the same numbers. We’ll keep this bill open for you.",
    ),
  ).toBeTruthy();
  expect(screen.getByTestId("bill-approve").props.accessibilityState).toMatchObject({
    disabled: true,
  });
  expect(screen.getByTestId("bill-approve").props.accessibilityHint).toBe("Needs connection");
  await fireEvent.press(approve);
  expect(api.calls.some((call) => call.startsWith("POST"))).toBe(false);
  await goOnline(true);
});

test("Y-02-T26: approve from the detail: the sheet summarises supplier, account, tax, amount", async () => {
  const { api } = await open(`/bills/${BILL_IDS.within}`);
  await fireEvent.press(await screen.findByTestId("bill-approve"));
  const sheet = await screen.findByTestId("approve-sheet");
  for (const text of ["Maple Lumber Ltd.", "ML-4410", "5100 Materials", "$143.81"]) {
    expect(within(sheet).getByText(text)).toBeTruthy();
  }
  await fireEvent.press(within(sheet).getByText("Approve $1,250.00"));
  await waitFor(() => expect(api.calls).toContain(`POST approve bill ${BILL_IDS.within}`));
  await waitFor(() =>
    expect(api.calls.filter((call) => call === `GET bill ${BILL_IDS.within}`).length).toBe(2),
  );
});

test("Y-02-T25: a bill another person already approved shows who, and no decision buttons", async () => {
  await open(`/bills/${BILL_IDS.over}`, {
    bills: [],
    billDetails: {
      [BILL_IDS.over]: billDetail({
        id: BILL_IDS.over,
        number: "BILL-0004",
        status: "awaiting_payment",
        status_label: "Awaiting payment",
        approved_at: "2026-12-15T15:00:00Z",
        approved_by: "Avery Owner",
      }),
    },
  });
  expect(await screen.findByTestId("bill-decided")).toBeTruthy();
  expect(screen.getByText(/Approved by Avery Owner on/)).toBeTruthy();
  expect(screen.queryByTestId("bill-approve")).toBeNull();
});

test("Y-02-T27: the claim detail shows the receipt; the submitter can't approve their own claim", async () => {
  await open(`/expense-claims/${CLAIM_IDS.mine}`, {
    claims: [claimRow({ id: CLAIM_IDS.mine, mine: true, can_approve: false, blocked: "self" })],
    claimDetails: {
      [CLAIM_IDS.mine]: claimDetail({
        id: CLAIM_IDS.mine,
        can_approve: false,
        blocked: "self",
        claimant: { id: "u-1", name: "Ada Birch" },
      }),
    },
  });
  expect(await screen.findByTestId("claim-detail")).toBeTruthy();
  expect(screen.getByText("Ada Birch")).toBeTruthy();
  expect(screen.getByTestId(`attachment-${DOC_IDS.receipt}`)).toBeTruthy();
  const approve = screen.getByTestId("claim-approve");
  expect(approve.props.accessibilityState).toMatchObject({ disabled: true });
  expect(approve.props.accessibilityHint).toBe(
    "This is your own expense claim, so someone else has to approve it.",
  );
  expect(screen.getByTestId("claim-reject").props.accessibilityState).toMatchObject({
    disabled: true,
  });
});

test("Y-02-T27: an approver opens the receipt photo and rejects the claim with a reason", async () => {
  const { api } = await open(`/expense-claims/${CLAIM_IDS.theirs}`);
  await fireEvent.press(await screen.findByTestId(`attachment-${DOC_IDS.receipt}`));
  expect(await screen.findByTestId("attachment-image")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("attachment-viewer-close"));

  await fireEvent.press(screen.getByTestId("claim-reject"));
  const sheet = await screen.findByTestId("reject-sheet");
  await fireEvent.press(within(sheet).getByRole("button", { name: "Missing receipt or invoice" }));
  await fireEvent.press(within(sheet).getByRole("button", { name: "Reject" }));
  await waitFor(() => expect(api.calls).toContain(`POST reject claim ${CLAIM_IDS.theirs}`));
  expect(api.bodies[0]).toEqual({ reason: "Missing receipt or invoice" });
  expect(await screen.findByText("Expense claim rejected.")).toBeTruthy();
});

// Y-02-T24 / T26 / T27 — the Approvals tab through the real routes (RNTL + MSW): the bills awaiting
// approval with supplier, amount, due date, limit indicator, duplicate flag and PO match; an
// over-limit bill shows a disabled Approve with the reason; the approve / reject sheet (reason
// templates kept per person, approver ≠ creator, the $5,000 limit refusal, "already decided");
// expense claims for roles that approve them (the submitter can't approve their own).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { savedReasons } from "@/features/approvals/reasonTemplates";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  BILL_IDS,
  CLAIM_IDS,
  REFUSALS,
  approvalsEndpoints,
  billRow,
  claimRow,
  section,
  type ApprovalsEndpointsOptions,
} from "@/test/approvals";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, delay, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const mockPushPermission = jest.fn(async () => "granted" as const);
jest.mock("@/push", () => ({
  ...jest.requireActual<object>("@/push"),
  requestPushPermissionAfter: (...args: unknown[]) => mockPushPermission(...(args as [])),
}));
const mockPositiveMoment = jest.fn(async () => "notYet" as const);
jest.mock("@/review", () => ({
  ...jest.requireActual<object>("@/review"),
  recordPositiveMoment: (...args: unknown[]) => mockPositiveMoment(...(args as [])),
}));

// Whole-app renders on two shared cores: the first one compiles every route.
jest.setTimeout(30_000);

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  mockPushPermission.mockClear();
  mockPositiveMoment.mockClear();
});

const BILLS = [
  billRow({
    id: BILL_IDS.within,
    amount: "5000.00",
    duplicates: 1,
    duplicate_message: "ML-4409 from Maple Lumber Ltd. looks like this bill.",
    match: "green",
    purchase_order: { id: "po-1", number: "PO-0012" },
    due_date: "2026-12-10",
    overdue: true,
  }),
  billRow({
    id: BILL_IDS.over,
    supplier: { id: "s-2", name: "Lakeshore Electric" },
    supplier_invoice_no: "LE-77",
    amount: "5001.00",
    can_approve: false,
    blocked: "limit",
    match: "red",
    purchase_order: { id: "po-2", number: "PO-0013" },
  }),
  billRow({
    id: BILL_IDS.own,
    supplier: { id: "s-3", name: "Staples" },
    amount: "50.00",
    mine: true,
    can_approve: false,
    blocked: "self",
  }),
];

async function openTab(options: ApprovalsEndpointsOptions = {}) {
  const api = approvalsEndpoints({ bills: BILLS, ...options });
  server.use(...shellEndpoints({ organisations: [organisation()] }), ...api.handlers);
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/approvals" });
  await waitFor(() => expect(app.getPathname()).toBe("/approvals"));
  return { app, api };
}

test("Y-02-T24: each bill shows supplier, amount, due date, limit, duplicate and PO match; over-limit Approve is disabled with the reason", async () => {
  await openTab();
  const within = await screen.findByTestId(`bill-row-${BILL_IDS.within}`);
  expect(within_text(within)).toEqual(
    expect.arrayContaining([
      "Maple Lumber Ltd.",
      "Overdue since 10 Dec 2026 · ML-4410",
      "$5,000.00",
      "Within your limit of $5,000.00",
      "Possible duplicate",
      "PO PO-0012: matches",
    ]),
  );
  const approveWithin = screen.getByTestId(`approve-${BILL_IDS.within}`);
  expect(approveWithin.props.accessibilityState).toMatchObject({ disabled: false });

  const over = screen.getByTestId(`bill-row-${BILL_IDS.over}`);
  const overText = within_text(over);
  expect(overText).toEqual(
    expect.arrayContaining([
      "Lakeshore Electric",
      "$5,001.00",
      "Over your limit of $5,000.00",
      "PO PO-0013: doesn’t match",
      "You can approve bills up to $5,000.00. This bill is $5,001.00 — ask an owner or admin to approve it.",
    ]),
  );
  const approveOver = screen.getByTestId(`approve-${BILL_IDS.over}`);
  expect(approveOver.props.accessibilityState).toMatchObject({ disabled: true });
  expect(approveOver.props.accessibilityHint).toBe(
    "You can approve bills up to $5,000.00. This bill is $5,001.00 — ask an owner or admin to approve it.",
  );
  // Sending back isn't limited by the amount.
  expect(screen.getByTestId(`reject-${BILL_IDS.over}`).props.accessibilityState).toMatchObject({
    disabled: false,
  });

  const own = screen.getByTestId(`bill-row-${BILL_IDS.own}`);
  expect(within_text(own)).toEqual(expect.arrayContaining(["You created this"]));
  expect(screen.getByTestId(`approve-${BILL_IDS.own}`).props.accessibilityHint).toBe(
    "You wrote or submitted this bill, so someone else has to approve it.",
  );
  expect(screen.getByTestId(`reject-${BILL_IDS.own}`).props.accessibilityState).toMatchObject({
    disabled: true,
  });
  // The segment counts what the person can approve.
  expect(screen.getByTestId("approvals-segments")).toBeTruthy();
});

function within_text(node: Parameters<typeof within>[0]): string[] {
  return within(node)
    .queryAllByText(/.+/, { includeHiddenElements: true })
    .map((el) => {
      const children = el.props.children as unknown;
      return Array.isArray(children) ? children.join("") : String(children);
    });
}

test("Y-02-T24: loading skeleton, then empty → all caught up", async () => {
  const api = approvalsEndpoints({ bills: [], claims: [] });
  server.use(
    ...shellEndpoints({ organisations: [organisation()] }),
    http.get(apiUrl("/api/v1/mobile/approvals"), async () => {
      await delay(2000);
      return undefined;
    }),
    ...api.handlers,
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: "/approvals" });
  expect(await screen.findByTestId("approvals-loading")).toBeTruthy();
  expect(await screen.findByTestId("approvals-bills-empty", {}, { timeout: 5000 })).toBeTruthy();
  expect(screen.getByText("You’re all caught up")).toBeTruthy();
});

test("Y-02-T24: an error with Try again, then the list", async () => {
  let fail = true;
  const api = approvalsEndpoints({ bills: BILLS });
  server.use(
    ...shellEndpoints({ organisations: [organisation()] }),
    http.get(apiUrl("/api/v1/mobile/approvals"), () =>
      fail
        ? HttpResponse.json(
            { detail: "Server error.", code: "server_error" },
            { status: 500, headers: { "X-Request-ID": "mob-abc" } },
          )
        : undefined,
    ),
    ...api.handlers,
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: "/approvals" });
  const error = await screen.findByTestId("approvals-error");
  fail = false;
  await fireEvent.press(within(error).getByRole("button", { name: "Try again" }));
  expect(await screen.findByTestId(`bill-row-${BILL_IDS.within}`)).toBeTruthy();
});

test("Y-02-T24: a section the package lacks shows the gated card; a role without approvals sees why", async () => {
  await openTab({
    billsSection: {
      state: "gated",
      limit: null,
      count: 0,
      results: [],
      gated: {
        feature: "accounting.bills.approve",
        product: "accounting",
        product_name: "Accounting",
        packages: [],
        detail: "This comes with Accounting.",
      },
    },
    claimsSection: section([], {
      state: "forbidden",
      forbidden: { permission: "x", detail: "No." },
    }),
  });
  expect(await screen.findByTestId("approvals-bills-gated")).toBeTruthy();
  expect(screen.queryByTestId("approvals-segments")).toBeNull(); // claims hidden: not for this role
});

test("Y-02-T24: neither list for the role → nothing to approve", async () => {
  const forbidden = section([], { state: "forbidden", forbidden: { permission: "x", detail: "" } });
  await openTab({ billsSection: forbidden, claimsSection: forbidden });
  expect(await screen.findByTestId("approvals-none-for-role")).toBeTruthy();
});

test("Y-02-T26: approve → confirm sheet with the amount → approved, lists refetched, push asked after the first approval", async () => {
  const { api } = await openTab();
  await fireEvent.press(await screen.findByTestId(`approve-${BILL_IDS.within}`));
  const sheet = await screen.findByTestId("approve-sheet");
  expect(within(sheet).getByText("Approve this bill?")).toBeTruthy();
  expect(within(sheet).getByText("Maple Lumber Ltd.")).toBeTruthy();
  await fireEvent.press(within(sheet).getByText("Approve $5,000.00"));
  await waitFor(() => expect(api.calls).toContain(`POST approve bill ${BILL_IDS.within}`));
  expect(await screen.findByText("Bill approved.")).toBeTruthy();
  await waitFor(() =>
    expect(api.calls.filter((call) => call.startsWith("GET approvals")).length).toBe(2),
  );
  expect(mockPushPermission).toHaveBeenCalledWith("approval");
  // Y-04-T25: an approval is a positive moment for the store review prompt.
  expect(mockPositiveMoment).toHaveBeenCalledWith("approval");
  // A matched (green) PO: no variance flag sent.
  expect(api.bodies[0]).toEqual({});
});

test("Y-02-T26: the server refuses $5,001.00 to a $5,000 approver — the sheet says why", async () => {
  // The list said "within" (a limit lowered meanwhile): the server is the authority.
  const { api } = await openTab({
    bills: [billRow({ id: BILL_IDS.over, amount: "5001.00" })],
    decide: () => REFUSALS.limit(),
  });
  await fireEvent.press(await screen.findByTestId(`approve-${BILL_IDS.over}`));
  await fireEvent.press(await screen.findByText("Approve $5,001.00"));
  const problem = await screen.findByTestId("decision-problem");
  expect(problem.props.children).toBe(
    "You can approve bills up to $5,000.00. This bill is $5,001.00 — ask an owner or admin to approve it.",
  );
  expect(api.calls).toContain(`POST approve bill ${BILL_IDS.over}`);
  expect(mockPushPermission).not.toHaveBeenCalled();
  expect(mockPositiveMoment).not.toHaveBeenCalled();
});

test("Y-02-T26: the creator can't approve their own bill (server code mapped)", async () => {
  await openTab({ bills: [billRow()], decide: () => REFUSALS.selfBill() });
  await fireEvent.press(await screen.findByTestId(`approve-${BILL_IDS.within}`));
  await fireEvent.press(await screen.findByText("Approve $1,250.00"));
  expect((await screen.findByTestId("decision-problem")).props.children).toBe(
    "You wrote or submitted this bill, so someone else has to approve it.",
  );
});

test.each([
  ["already decided (400 not_draft)", REFUSALS.alreadyDecided],
  ["409 conflict", REFUSALS.conflict],
])(
  "Y-02-T26: %s → the sheet closes, the list reloads, the person is told",
  async (_name, refusal) => {
    const { api } = await openTab({ bills: [billRow()], decide: () => refusal() });
    await fireEvent.press(await screen.findByTestId(`approve-${BILL_IDS.within}`));
    await fireEvent.press(await screen.findByText("Approve $1,250.00"));
    expect(
      await screen.findByText(
        "Someone already approved or rejected this bill. We’ve loaded the latest.",
      ),
    ).toBeTruthy();
    await waitFor(() =>
      expect(api.calls.filter((call) => call.startsWith("GET approvals")).length).toBe(2),
    );
    await waitFor(() => expect(screen.queryByTestId("approve-sheet")).toBeNull());
  },
);

test("Y-02-T26: reject needs a reason; quick replies fill it; the reason is remembered for this person", async () => {
  const { api } = await openTab({ bills: [billRow()] });
  await fireEvent.press(await screen.findByTestId(`reject-${BILL_IDS.within}`));
  const sheet = await screen.findByTestId("reject-sheet");
  const confirm = within(sheet).getByRole("button", { name: "Reject" });
  expect(confirm.props.accessibilityState).toMatchObject({ disabled: true });
  expect(confirm.props.accessibilityHint).toBe("Add a reason first");

  await fireEvent.press(within(sheet).getByRole("button", { name: "Wrong supplier" }));
  expect(within(sheet).getByTestId("reject-reason").props.value).toBe("Wrong supplier");
  await fireEvent.changeText(
    within(sheet).getByTestId("reject-reason"),
    "Invoice is for the Kingston site",
  );
  await fireEvent.press(within(sheet).getByRole("button", { name: "Reject" }));
  await waitFor(() => expect(api.calls).toContain(`POST reject bill ${BILL_IDS.within}`));
  expect(api.bodies[0]).toEqual({ reason: "Invoice is for the Kingston site" });
  expect(await screen.findByText("Bill rejected and sent back to draft.")).toBeTruthy();
  expect(savedReasons()).toEqual(["Invoice is for the Kingston site"]);
  expect(mockPushPermission).not.toHaveBeenCalled();

  // Next time, the person's own reason is the first quick reply.
  await fireEvent.press(await screen.findByTestId(`reject-${BILL_IDS.within}`));
  const again = await screen.findByTestId("reject-sheet");
  expect(within(again).getByTestId("reason-template-0").props.accessibilityLabel).toBe(
    "Invoice is for the Kingston site",
  );
});

test("Y-02-T26: a bill with a PO variance is approved with the variance accepted", async () => {
  const { api } = await openTab({
    bills: [billRow({ match: "amber", purchase_order: { id: "po-1", number: "PO-0012" } })],
  });
  await fireEvent.press(await screen.findByTestId(`approve-${BILL_IDS.within}`));
  const sheet = await screen.findByTestId("approve-sheet");
  expect(
    within(sheet).getByText(
      "This bill doesn’t fully match its purchase order and receipts. Approving accepts the variance.",
    ),
  ).toBeTruthy();
  await fireEvent.press(within(sheet).getByText("Approve $1,250.00"));
  await waitFor(() => expect(api.bodies[0]).toEqual({ with_variance: true }));
});

test("Y-02-T27: expense claims for a role that approves them; the submitter can't approve their own", async () => {
  const { api } = await openTab({
    claims: [
      claimRow(),
      claimRow({
        id: CLAIM_IDS.mine,
        number: "EXP-0008",
        title: "Ottawa trip",
        claimant: { id: "u-1", name: "Ada Birch" },
        mine: true,
        can_approve: false,
        blocked: "self",
      }),
    ],
  });
  await fireEvent.press(await screen.findByRole("tab", { name: /Expense claims/ }));
  const mine = await screen.findByTestId(`claim-row-${CLAIM_IDS.mine}`);
  expect(within(mine).getByText("Your claim")).toBeTruthy();
  expect(screen.getByTestId(`approve-${CLAIM_IDS.mine}`).props.accessibilityHint).toBe(
    "This is your own expense claim, so someone else has to approve it.",
  );
  expect(screen.getByTestId(`approve-${CLAIM_IDS.mine}`).props.accessibilityState).toMatchObject({
    disabled: true,
  });
  const theirs = screen.getByTestId(`claim-row-${CLAIM_IDS.theirs}`);
  expect(within(theirs).getByText("Sam Sales")).toBeTruthy();
  expect(within(theirs).getByText("EXP-0007 · Kingston client visit")).toBeTruthy();
  expect(within(theirs).getByText("Within your limit of $1,000.00")).toBeTruthy();
  expect(within(theirs).getByText("1 receipt")).toBeTruthy();

  await fireEvent.press(screen.getByTestId(`approve-${CLAIM_IDS.theirs}`));
  const sheet = await screen.findByTestId("approve-sheet");
  expect(within(sheet).getByText("Approve this expense claim?")).toBeTruthy();
  await fireEvent.press(within(sheet).getByText("Approve $56.50"));
  await waitFor(() => expect(api.calls).toContain(`POST approve claim ${CLAIM_IDS.theirs}`));
  expect(await screen.findByText("Expense claim approved.")).toBeTruthy();
});

test("Y-02-T27: the server refuses the submitter's own claim (code mapped)", async () => {
  await openTab({ bills: [], claims: [claimRow()], decide: () => REFUSALS.selfClaim() });
  await fireEvent.press(await screen.findByRole("tab", { name: /Expense claims/ }));
  await fireEvent.press(await screen.findByTestId(`approve-${CLAIM_IDS.theirs}`));
  await fireEvent.press(await screen.findByText("Approve $56.50"));
  expect((await screen.findByTestId("decision-problem")).props.children).toBe(
    "This is your own expense claim, so someone else has to approve it.",
  );
});

test("Y-02-T24: a tap on a bill opens its detail", async () => {
  const { app } = await openTab({ bills: [billRow()] });
  await fireEvent.press(await screen.findByTestId(`bill-open-${BILL_IDS.within}`));
  await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL_IDS.within}`));
  expect(await screen.findByTestId("bill-detail")).toBeTruthy();
});

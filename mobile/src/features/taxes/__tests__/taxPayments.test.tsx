// Y-02-T35 — Tax payments status, driven through the real routes (RNTL + MSW, the Detox row):
// amounts owing by registration and period, due-date countdown, status chips with the web's
// words, a paid period's confirmation number, "Pay on web" (expo-web-browser to the web pay
// review), gated without the Tax product (bootstrap and 402), loading / empty / error + retry,
// offline, fr-CA.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import * as WebBrowser from "expo-web-browser";
import * as fs from "node:fs";
import * as path from "node:path";

import { webUrl } from "@/features/more/web";
import { addDays, todayIn } from "@/format";
import {
  BIRCH,
  entitlementsBody,
  entitlementsEndpoint,
  gated402,
  openMore,
  resetMoreState,
} from "@/test/more";
import { apiUrl, delay, http, HttpResponse } from "@/test/msw";
import { goOnline } from "@/test/net";

jest.mock("expo-web-browser", () => ({
  openBrowserAsync: jest.fn(() => Promise.resolve({ type: "opened" })),
}));

jest.setTimeout(30_000);

const TODAY = todayIn("America/Toronto");
const IDS = {
  gstQ3: "11111111-0000-4000-8000-000000000001",
  qst: "11111111-0000-4000-8000-000000000002",
  payroll: "11111111-0000-4000-8000-000000000003",
  instalment: "11111111-0000-4000-8000-000000000004",
  gstQ2: "11111111-0000-4000-8000-000000000005",
  payrollPayment: "22222222-0000-4000-8000-000000000003",
  instalmentPayment: "22222222-0000-4000-8000-000000000004",
  gstQ2Payment: "22222222-0000-4000-8000-000000000005",
};

function obligation(id: string, fields: Record<string, unknown>) {
  return {
    id,
    kind: "gst_hst",
    kind_label: "GST/HST",
    agency: "cra",
    agency_label: "Canada Revenue Agency",
    label: "GST/HST",
    registration: "reg-1",
    program_account: "123456789RT0001",
    period_start: "2026-07-01",
    period_end: "2026-09-30",
    due_date: addDays(TODAY, 5),
    amount_due: "4210.55",
    paid_elsewhere: "0.00",
    amount_paid: "0.00",
    balance: "4210.55",
    status: "owing",
    status_label: "Owing",
    return_filed: true,
    payable: true,
    in_flight: null,
    tab: "owing",
    ...fields,
  };
}

function inFlight(id: string, status: string, amount: string) {
  return {
    id,
    status,
    status_label: status,
    amount,
    route: "provider",
    scheduled_for: null,
    initiated_by: { id: "u1", name: "Ada Birch" },
    created_at: "2026-12-10T15:00:00Z",
  };
}

const OBLIGATIONS = [
  obligation(IDS.gstQ3, { label: "GST/HST — Jul to Sep 2026" }),
  obligation(IDS.qst, {
    kind: "qst",
    kind_label: "QST",
    agency: "rq",
    label: "QST — Jul to Sep 2026",
    program_account: "1234567890TQ0001",
    due_date: addDays(TODAY, -2),
    balance: "1890.00",
    amount_due: "1890.00",
  }),
  obligation(IDS.payroll, {
    kind: "payroll_remittance",
    kind_label: "Payroll source deductions",
    label: "Source deductions — November 2026",
    program_account: "123456789RP0001",
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    due_date: addDays(TODAY, 1),
    balance: "3120.40",
    payable: false,
    in_flight: inFlight(IDS.payrollPayment, "submitted", "3120.40"),
    tab: "in_progress",
  }),
  obligation(IDS.instalment, {
    kind: "corp_instalment",
    kind_label: "Corporate tax instalment",
    label: "Corporate instalment — December 2026",
    program_account: "123456789RC0001",
    period_start: null,
    period_end: null,
    due_date: addDays(TODAY, 15),
    balance: "2500.00",
    payable: false,
    in_flight: inFlight(IDS.instalmentPayment, "scheduled", "2500.00"),
    tab: "scheduled",
  }),
  obligation(IDS.gstQ2, {
    label: "GST/HST — Apr to Jun 2026",
    period_start: "2026-04-01",
    period_end: "2026-06-30",
    due_date: "2026-07-31",
    amount_paid: "3980.12",
    balance: "0.00",
    status: "paid",
    payable: false,
    tab: "paid",
  }),
];

function obligationsBody(results = OBLIGATIONS) {
  const counts = { owing: 0, scheduled: 0, in_progress: 0, paid: 0 } as Record<string, number>;
  for (const row of results) counts[row.tab as string] = (counts[row.tab as string] ?? 0) + 1;
  return {
    results,
    counts,
    owing_total: results.length ? "6100.55" : "0.00",
    gated: [],
    route: { route: "provider", provider_key: "sandbox", label: "Sandbox" },
    bank_accounts: [],
    kinds: [],
    can: { initiate: true, approve: true },
  };
}

function payment(id: string, obligationId: string, status: string, extra: Record<string, unknown>) {
  const row = OBLIGATIONS.find((o) => o.id === obligationId) as ReturnType<typeof obligation>;
  return {
    ...inFlight(id, status, "3980.12"),
    obligation: {
      id: obligationId,
      label: row.label,
      kind: row.kind,
      agency: row.agency,
      program_account: row.program_account,
      due_date: row.due_date,
    },
    currency: "CAD",
    route_label: "Payment provider",
    provider_key: "sandbox",
    provider_ref: "p-1",
    attempt_no: 1,
    confirmation_no: "",
    failure_reason: "",
    source_account: { id: "b1", name: "RBC Chequing" },
    payment_date: "2026-07-28",
    journal: null,
    receipt: null,
    approved_by: null,
    submitted_at: null,
    confirmed_at: null,
    next_step: null,
    posting_error: "",
    bank_file: null,
    ...extra,
  };
}

const PAYMENTS = [
  payment(IDS.payrollPayment, IDS.payroll, "submitted", { amount: "3120.40" }),
  payment(IDS.gstQ2Payment, IDS.gstQ2, "confirmed", { confirmation_no: "RC-88421" }),
  payment("33333333-0000-4000-8000-000000000009", IDS.gstQ2, "failed", {
    failure_reason: "Insufficient funds",
  }),
];

function detail(row: ReturnType<typeof payment>) {
  return {
    ...row,
    timeline: [
      {
        from: null,
        from_label: null,
        to: "initiated",
        to_label: "Initiated",
        source: "user",
        source_label: "Person",
        actor: { id: "u1", name: "Ada Birch" },
        note: "",
        at: "2026-07-28T14:00:00Z",
        data: {},
      },
      {
        from: "initiated",
        from_label: "Initiated",
        to: row.status,
        to_label: row.status,
        source: "provider",
        source_label: "Provider",
        actor: null,
        note: "",
        at: "2026-07-29T14:00:00Z",
        data: {},
      },
    ],
    can: { approve: false, cancel: false, send: false, retry: false },
  };
}

const ALL_FEATURES = ["tax.payments.read", "tax.payments.write", "payroll.core.read"];

function taxHandlers({
  features = ALL_FEATURES,
  obligations = () => HttpResponse.json(obligationsBody()),
  requests = [] as string[],
}: {
  features?: string[];
  obligations?: () => Response | Promise<Response>;
  requests?: string[];
} = {}) {
  return [
    entitlementsEndpoint(entitlementsBody(features)),
    http.get(apiUrl("/api/v1/o/:org/tax-payments/obligations/"), () => {
      requests.push("obligations");
      return obligations();
    }),
    http.get(apiUrl("/api/v1/o/:org/tax-payments/payments/"), () =>
      HttpResponse.json({ results: PAYMENTS }),
    ),
    http.get(apiUrl("/api/v1/o/:org/tax-payments/payments/:id"), ({ params }) => {
      const found = PAYMENTS.find((p) => p.id === params.id);
      return found
        ? HttpResponse.json(detail(found))
        : HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 });
    }),
  ];
}

beforeEach(() => {
  resetMoreState();
  jest.mocked(WebBrowser.openBrowserAsync).mockClear();
});

test("More ▸ Tax payments opens the owing amounts by registration with countdowns", async () => {
  const app = await openMore("/more", taxHandlers());
  await fireEvent.press(await screen.findByTestId("more-row-tax-payments"));
  await waitFor(() => expect(app.getPathname()).toBe("/tax-payments"));

  const owing = await screen.findByTestId("tax-owing");
  expect(within(owing).getByText("$6,100.55")).toBeTruthy();
  expect(within(owing).getByText("2 amounts to pay")).toBeTruthy();
  // grouped by registration (kind · program account)
  expect(screen.getByText("GST/HST · 123456789RT0001")).toBeTruthy();
  expect(screen.getByText("QST · 1234567890TQ0001")).toBeTruthy();

  const gst = screen.getByTestId(`tax-obligation-${IDS.gstQ3}`);
  expect(within(gst).getByText("$4,210.55")).toBeTruthy();
  expect(within(gst).getByText("Due in 5 days")).toBeTruthy();
  expect(within(gst).getByText("Owing")).toBeTruthy();
  expect(within(gst).getByText(/^1 Jul 2026 to 30 Sep 2026$/)).toBeTruthy();
  expect(
    within(screen.getByTestId(`tax-obligation-${IDS.qst}`)).getByText("2 days overdue"),
  ).toBeTruthy();

  await fireEvent.press(within(gst).getByTestId(`tax-pay-${IDS.gstQ3}`));
  expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith(
    webUrl(`/o/${BIRCH.id}/tax/payments?obligation=${IDS.gstQ3}`),
  );
});

test("in-progress and scheduled payments show the web's status words and open the payment", async () => {
  const app = await openMore("/tax-payments", taxHandlers());
  await fireEvent.press(await screen.findByTestId("tax-tabs-scheduled"));
  const instalment = await screen.findByTestId(`tax-obligation-${IDS.instalment}`);
  expect(within(instalment).getByText("Scheduled")).toBeTruthy();
  expect(within(instalment).getByText("Due in 15 days")).toBeTruthy();
  expect(screen.queryByTestId(`tax-pay-${IDS.instalment}`)).toBeNull();

  await fireEvent.press(screen.getByTestId("tax-tabs-in_progress"));
  const payroll = await screen.findByTestId(`tax-obligation-${IDS.payroll}`);
  expect(within(payroll).getByText("Submitted")).toBeTruthy();
  expect(within(payroll).getByText("Due tomorrow")).toBeTruthy();
  await fireEvent.press(payroll);
  await waitFor(() => expect(app.getPathname()).toBe(`/tax-payments/${IDS.payrollPayment}`));
  const summary = await screen.findByTestId("tax-payment-summary");
  expect(within(summary).getByText("Submitted")).toBeTruthy();
  expect(within(summary).getByText("No confirmation number yet")).toBeTruthy();
  expect(within(summary).getByText("$3,120.40")).toBeTruthy();
});

test("a paid period shows its confirmation number, here and on the payment", async () => {
  const app = await openMore("/tax-payments", taxHandlers());
  await fireEvent.press(await screen.findByTestId("tax-tabs-paid"));
  const paid = await screen.findByTestId(`tax-obligation-${IDS.gstQ2}`);
  expect(within(paid).getByText("Paid")).toBeTruthy();
  await waitFor(() =>
    expect(within(paid).getByTestId(`tax-confirmation-${IDS.gstQ2}`).props.children).toBe(
      "Confirmation RC-88421",
    ),
  );
  expect(within(paid).queryByText(/Due/)).toBeNull();

  await fireEvent.press(paid);
  await waitFor(() => expect(app.getPathname()).toBe(`/tax-payments/${IDS.gstQ2Payment}`));
  const summary = await screen.findByTestId("tax-payment-summary");
  expect(within(summary).getByText("Confirmed")).toBeTruthy();
  expect(within(summary).getByText("RC-88421")).toBeTruthy();
  expect(screen.getByTestId("tax-payment-event-1")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("tax-payment-web"));
  expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith(
    webUrl(`/o/${BIRCH.id}/tax/payments/${IDS.gstQ2Payment}`),
  );
});

test("a failed payment says why and offers to try again on the web", async () => {
  await openMore("/tax-payments/33333333-0000-4000-8000-000000000009", taxHandlers());
  const summary = await screen.findByTestId("tax-payment-summary");
  expect(within(summary).getByText("Failed")).toBeTruthy();
  expect(within(summary).getByText("Insufficient funds")).toBeTruthy();
  await fireEvent.press(screen.getByText("Try again on web"));
  expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith(
    webUrl(`/o/${BIRCH.id}/tax/payments?obligation=${IDS.gstQ2}`),
  );
});

test("gated without the Tax product: a GatedCard, no tax request", async () => {
  const requests: string[] = [];
  await openMore("/tax-payments", taxHandlers({ features: ["accounting.core.read"], requests }));
  const card = await screen.findByTestId("tax-payments-gated");
  expect(within(card).getAllByText(/Tax/).length).toBeGreaterThan(0);
  // store rules (A8 / G7): no link to buy on the web
  expect(within(card).queryByText("See packages on the web")).toBeNull();
  expect(requests).toEqual([]);
});

test("gated by the server (402 after a downgrade): the gated screen names Tax", async () => {
  await openMore(
    "/tax-payments",
    taxHandlers({ obligations: () => gated402("tax.payments.read", "tax") }),
  );
  expect(await screen.findByTestId("gated-screen")).toBeTruthy();
  expect(screen.getAllByText(/Tax/).length).toBeGreaterThan(0);
});

test("loading skeleton, then an error with retry, then the list", async () => {
  let calls = 0;
  await openMore(
    "/tax-payments",
    taxHandlers({
      obligations: async () => {
        calls += 1;
        await delay(400);
        return calls === 1
          ? HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 500 })
          : HttpResponse.json(obligationsBody());
      },
    }),
  );
  expect(await screen.findByTestId("tax-payments-loading")).toBeTruthy();
  const retry = await screen.findByText("Try again", {}, { timeout: 8000 });
  await fireEvent.press(retry);
  expect(await screen.findByTestId("tax-owing")).toBeTruthy();
});

test("nothing owing: the empty state, $0.00", async () => {
  await openMore(
    "/tax-payments",
    taxHandlers({ obligations: () => HttpResponse.json(obligationsBody([])) }),
  );
  expect(await screen.findByTestId("tax-empty-owing")).toBeTruthy();
  expect(within(screen.getByTestId("tax-owing")).getByText("$0.00")).toBeTruthy();
});

test("offline: the full-screen offline state", async () => {
  await openMore("/tax-payments", taxHandlers());
  await screen.findByTestId("tax-owing");
  await goOnline(false);
  expect(await screen.findByTestId("offline-screen")).toBeTruthy();
  await goOnline(true);
  expect(await screen.findByTestId("tax-owing")).toBeTruthy();
});

test("fr-CA: Canadian French words, same statuses as the web", async () => {
  await openMore("/tax-payments", taxHandlers(), "fr-CA");
  const gst = await screen.findByTestId(`tax-obligation-${IDS.gstQ3}`);
  expect(within(gst).getByText("Échéance dans 5 jours")).toBeTruthy();
  expect(within(gst).getByText("À payer")).toBeTruthy();
  expect(within(gst).getByText("4 210,55 $")).toBeTruthy();
  expect(screen.getByText("TPS/TVH · 123456789RT0001")).toBeTruthy();
  expect(within(gst).getByText("Payer sur le Web")).toBeTruthy();
});

test("status words equal the web catalogue's (tax.payments.status) in both languages", () => {
  for (const locale of ["en-CA", "fr-CA"]) {
    const file = path.resolve(__dirname, `../../../../../frontend/messages/${locale}.json`);
    const catalogue = JSON.parse(fs.readFileSync(file, "utf8")) as {
      tax: { payments: { status: Record<string, string> } };
      mobileMore: { taxes: { status: Record<string, string> } };
    };
    expect(catalogue.mobileMore.taxes.status).toEqual(catalogue.tax.payments.status);
  }
});

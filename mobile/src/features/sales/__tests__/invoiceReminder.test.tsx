// Y-02-T21 — Send reminder (D-07) with its preview: More › Send reminder shows what the server
// would send now (dry run) and sends it; a paid or disputed invoice has no reminder action; an
// invoice the rules refuse (paused) says why and can't be sent (RNTL + MSW).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const birch = organisation();
const SLOW = { timeout: 5000 };
jest.setTimeout(30_000);

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

const PREVIEW = {
  eligible: true,
  reason: "",
  number: "101-1",
  amount_due: "1017.00",
  template: "invoice_reminder_overdue",
  offset_days: 7,
  language: "en-ca",
  to: ["ap@mapleleaf.ca"],
  subject: "Invoice 101-1 is overdue",
  text: "Hello, invoice 101-1 for $1,017.00 was due on Dec 9, 2026.",
  html: "<p>…</p>",
};

function reminderEndpoint(bodies: unknown[], preview = PREVIEW) {
  return http.post(apiUrl("/api/v1/o/:org/invoices/:id/reminders/send"), async ({ request }) => {
    const body = (await request.json()) as { dry_run: boolean };
    bodies.push(body);
    if (body.dry_run) return HttpResponse.json(preview);
    return HttpResponse.json(
      {
        log: {
          id: "log-1",
          offset_days: 7,
          status: "sent",
          reason: "",
          recipients: preview.to,
          at: "2026-12-16T15:00:00Z",
        },
        reminders: {
          paused: false,
          disputed: false,
          eligible: true,
          reason: "",
          amount_due: "1017.00",
          log: [],
        },
      },
      { status: 201 },
    );
  });
}

async function openInvoice(id: string = INVOICE_IDS.revised) {
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${id}` });
  await screen.findByTestId("invoice-detail", {}, SLOW);
}

test("More › Send reminder: preview, then send", async () => {
  const bodies: unknown[] = [];
  server.use(reminderEndpoint(bodies), ...invoiceEndpoints());
  await openInvoice();
  await fireEvent.press(await screen.findByTestId("action-more", {}, SLOW));
  await fireEvent.press(await screen.findByTestId("more-remind", {}, SLOW));
  const preview = await screen.findByTestId("reminder-preview", {}, SLOW);
  expect(within(preview).getByText("ap@mapleleaf.ca")).toBeTruthy();
  expect(within(preview).getByText("Invoice 101-1 is overdue")).toBeTruthy();
  expect(within(preview).getByText("Overdue")).toBeTruthy();
  expect(within(preview).getByText("$1,017.00")).toBeTruthy();
  expect(within(preview).getByText(/was due on Dec 9, 2026/)).toBeTruthy();
  expect(bodies).toEqual([{ language: "", dry_run: true }]);

  await fireEvent.press(screen.getByTestId("reminder-send"));
  expect(await screen.findByText("Reminder sent to ap@mapleleaf.ca", {}, SLOW)).toBeTruthy();
  expect(bodies).toEqual([
    { language: "", dry_run: true },
    { language: "", dry_run: false },
  ]);
});

test.each([
  [
    "paid",
    invoiceDetail({
      id: INVOICE_IDS.paid,
      status: "paid",
      amount_due: "0.00",
      amount_paid: "1017.00",
    }),
    { reason: "paid", eligible: false, disputed: false },
  ],
  [
    "disputed",
    invoiceDetail({ disputed: true }),
    { reason: "disputed", eligible: false, disputed: true },
  ],
])("a %s invoice has no reminder action", async (_name, detail, state) => {
  server.use(
    ...invoiceEndpoints({
      detail,
      reminders: { paused: false, amount_due: "0.00", log: [], ...state },
    }),
  );
  await openInvoice(detail.id);
  await fireEvent.press(await screen.findByTestId("action-more", {}, SLOW));
  expect(await screen.findByTestId("more-pdf")).toBeTruthy();
  expect(screen.queryByTestId("more-remind")).toBeNull();
});

test("an invoice the rules refuse says why and can't be sent", async () => {
  const bodies: unknown[] = [];
  server.use(
    reminderEndpoint(bodies, { ...PREVIEW, eligible: false, reason: "paused" }),
    ...invoiceEndpoints({
      reminders: {
        paused: true,
        disputed: false,
        eligible: false,
        reason: "paused",
        amount_due: "1017.00",
        log: [],
      },
    }),
  );
  await openInvoice();
  await fireEvent.press(await screen.findByTestId("action-more", {}, SLOW));
  await fireEvent.press(await screen.findByTestId("more-remind", {}, SLOW));
  expect(
    await screen.findByText(
      "No reminder can go out: reminders are paused for this invoice",
      {},
      SLOW,
    ),
  ).toBeTruthy();
  await fireEvent.press(screen.getByTestId("reminder-send"));
  await waitFor(() => expect(bodies).toEqual([{ language: "", dry_run: true }]));
});

// Y-02-T17 — approve & send from the invoice detail (RNTL + MSW): Send opens a ConfirmSheet with
// the total, the customer's email and the language; confirming a draft calls POST …/approve (the
// server posts the balanced JE — proven by the backend's tests) then POST …/email with the
// subject re-drafted in the chosen language, and the result says it's awaiting payment; a sent
// invoice is only emailed; online-only ("Needs connection", nothing sent); an approval rule that
// needs an approver stops at Awaiting approval; no email on file → can't send, says why.
import { onlineManager } from "@tanstack/react-query";
import { configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { emailDefaultsEndpoint } from "@/test/invoiceEditor";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline } from "@/test/net";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

const birch = organisation();
const DRAFT = invoiceDetail({
  id: INVOICE_IDS.draft,
  status: "draft",
  status_label: "Draft",
  number: "",
  number_display: "",
  revision: null,
  total: "1130.00",
  amount_due: "1130.00",
  approved_at: null,
  sent_at: null,
});

let calls: string[];
let emails: Record<string, unknown>[];
let defaults: URLSearchParams[];
let current: ReturnType<typeof invoiceDetail>;

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  calls = [];
  emails = [];
  defaults = [];
  current = DRAFT;
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    ...invoiceEndpoints({ detail: () => current }),
    emailDefaultsEndpoint(defaults),
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/approve"), () => {
      calls.push("approve");
      // The server's answer (invoice_detail): numbered, posted, Approved.
      current = {
        ...current,
        status: "approved",
        status_label: "Approved",
        number: "101",
        number_display: "101",
        revision: 0,
      };
      return HttpResponse.json(current);
    }),
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/email"), async ({ request }) => {
      calls.push("email");
      emails.push((await request.json()) as Record<string, unknown>);
      current = {
        ...current,
        status: "sent",
        status_label: "Sent",
        sent_at: "2026-12-16T15:00:00Z",
      };
      return HttpResponse.json({ id: "send-1", recipients: ["ap@mapleleaf.ca"] }, { status: 201 });
    }),
  );
});

afterEach(async () => {
  await goOnline(true);
  onlineManager.setOnline(true);
});

async function openInvoice(id: string = INVOICE_IDS.draft) {
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/invoices/${id}` });
  await screen.findByTestId("invoice-detail");
  return app;
}

async function openSheet() {
  await fireEvent.press(await screen.findByTestId("action-send"));
  const sheet = await screen.findByTestId("invoice-send");
  await waitFor(() => expect(within(sheet).getByText("ap@mapleleaf.ca")).toBeTruthy());
  return sheet;
}

test("a draft: the sheet shows total, email and language; approve then send → awaiting payment", async () => {
  await openInvoice();
  const sheet = await openSheet();
  expect(within(sheet).getByText("Approve and send invoice")).toBeTruthy();
  expect(within(sheet).getByText("Maple Leaf Supply")).toBeTruthy();
  expect(within(sheet).getAllByText("$1,130.00").length).toBeGreaterThan(0);
  expect(
    within(sheet).getByTestId("invoice-send-language-en-ca").props.accessibilityState,
  ).toMatchObject({ selected: true });
  expect(within(sheet).getByText(/Approving posts the invoice to the ledger/)).toBeTruthy();

  // French for this customer: the email is re-drafted in French.
  await fireEvent.press(within(sheet).getByTestId("invoice-send-language-fr-ca"));
  await waitFor(() => expect(defaults.at(-1)?.get("language")).toBe("fr-ca"));
  await fireEvent.press(within(sheet).getByText("Approve and send $1,130.00"));

  await waitFor(() => expect(calls).toEqual(["approve", "email"]));
  expect(emails[0]).toEqual({
    to: ["ap@mapleleaf.ca"],
    subject: "Facture 101 de Birch Garage",
    message: "Hello,\n\nHere is invoice 101.",
    language: "fr-ca",
  });
  expect(
    await screen.findByText(
      "Invoice 101 approved and sent to ap@mapleleaf.ca. It's now awaiting payment.",
    ),
  ).toBeTruthy();
  await waitFor(() => expect(screen.queryByTestId("invoice-send")).toBeNull());
  // The detail reloads: Sent, numbered 101.
  await waitFor(() =>
    expect(within(screen.getByTestId("invoice-status")).getByText("Sent")).toBeTruthy(),
  );
  expect(screen.getByText("Invoice 101")).toBeTruthy();
});

test("a sent invoice is only emailed again (no approve)", async () => {
  current = invoiceDetail(); // 101-1, Sent
  await openInvoice(INVOICE_IDS.revised);
  const sheet = await openSheet();
  expect(within(sheet).getByText("Send invoice 101-1")).toBeTruthy();
  await fireEvent.press(within(sheet).getByTestId("invoice-send-confirm"));
  await waitFor(() => expect(calls).toEqual(["email"]));
  expect(emails[0]).toMatchObject({ to: ["ap@mapleleaf.ca"], language: "en-ca" });
  expect(await screen.findByText("Invoice 101-1 sent to ap@mapleleaf.ca.")).toBeTruthy();
});

test("offline: Needs connection, nothing is approved or sent", async () => {
  await openInvoice();
  const sheet = await openSheet();
  await goOnline(false);
  // The record screen stays (only tabs show the offline screen); the button says why.
  await waitFor(() =>
    expect(screen.getByTestId("invoice-send-confirm").props.accessibilityHint).toBe(
      "Needs connection",
    ),
  );
  expect(within(sheet).getByText("ap@mapleleaf.ca")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("invoice-send-confirm"));
  await new Promise((r) => setTimeout(r, 200));
  expect(calls).toEqual([]);
});

test("an approval rule: the invoice waits for an approver and isn't emailed", async () => {
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/approve"), () => {
      calls.push("approve");
      return HttpResponse.json({
        ...DRAFT,
        status: "awaiting_approval",
        status_label: "Awaiting approval",
      });
    }),
  );
  await openInvoice();
  const sheet = await openSheet();
  await fireEvent.press(within(sheet).getByTestId("invoice-send-confirm"));
  expect(
    await screen.findByText(
      "The invoice needs an approver: it's now awaiting approval and is emailed once approved.",
    ),
  ).toBeTruthy();
  expect(calls).toEqual(["approve"]);
});

test("the server refuses the approval (AR lock): the sheet stays with its message", async () => {
  server.use(
    http.post(apiUrl("/api/v1/o/:org/invoices/:id/approve"), () =>
      HttpResponse.json(
        {
          code: "sales.invoice.locked",
          detail: "The invoice can't be approved: it is dated on or before the Sales lock date.",
        },
        { status: 400 },
      ),
    ),
  );
  await openInvoice();
  const sheet = await openSheet();
  await fireEvent.press(within(sheet).getByTestId("invoice-send-confirm"));
  expect(await within(sheet).findByTestId("invoice-send-error")).toHaveTextContent(
    /on or before the Sales lock date/,
  );
  expect(calls).toEqual([]);
});

test("no email on file: can't send, and says why", async () => {
  server.use(emailDefaultsEndpoint(defaults, { to: [] }));
  await openInvoice();
  await fireEvent.press(await screen.findByTestId("action-send"));
  const sheet = await screen.findByTestId("invoice-send");
  expect(await within(sheet).findByText("No email on file")).toBeTruthy();
  expect(screen.getByTestId("invoice-send-confirm").props.accessibilityHint).toBe(
    "Add the customer's email on the web to send it.",
  );
  await fireEvent.press(screen.getByTestId("invoice-send-confirm"));
  expect(calls).toEqual([]);
});

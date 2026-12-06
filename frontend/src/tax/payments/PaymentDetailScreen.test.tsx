import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { taxPaymentsBase } from "./api";
import { obligationDetail, PAY_ID, paymentDetail } from "./fixtures";
import { PaymentDetailScreen } from "./PaymentDetailScreen";

/**
 * G-09-T31 — payment detail: status timeline equals the events, confirmation, receipt, journal
 * link, cancel (confirm dialog + reason), retry after a failure with the assisted next step,
 * bank-file confirmation; axe.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const BASE = taxPaymentsBase("org-1");

const confirmed = paymentDetail({
  status: "confirmed",
  status_label: "Confirmed",
  confirmation_no: "CRA-77881",
  journal: { id: "j-1", number: 42 },
  receipt: { id: "d-1", name: "tax-payment-gst-hst-2026-09-30-55555555.pdf" },
  can: {
    approve: false,
    cancel: false,
    send: false,
    retry: false,
    download_bank_file: false,
    confirm_bank: false,
  },
  timeline: [
    ...paymentDetail().timeline,
    {
      from: "submitted",
      from_label: "Submitted",
      to: "confirmed",
      to_label: "Confirmed",
      source: "poller",
      source_label: "Status check",
      actor: null,
      note: "",
      at: "2026-10-20T15:06:00Z",
      data: { confirmation_no: "CRA-77881" },
    },
  ],
});

it("timeline equals the events; confirmation, journal link and receipt", async () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  serve((url) => {
    if (url.endsWith("/files/d-1/url?variant=file&download=1"))
      return { body: { url: "https://files.example/receipt.pdf", expires_at: "x" } };
    return { body: confirmed };
  });
  const { container } = renderWithIntl(<PaymentDetailScreen org="org-1" id={PAY_ID} />);
  await screen.findByRole("heading", {
    name: "$1,234.56 — GST/HST — 2026-07-01 to 2026-09-30",
    level: 1,
  });
  const events = within(container.querySelector("[data-timeline]") as HTMLElement).getAllByRole(
    "listitem",
  );
  expect(events.map((e) => e.getAttribute("data-event"))).toEqual([
    "initiated",
    "submitted",
    "confirmed",
  ]);
  expect(events[0]).toHaveTextContent("Omar Haddad");
  expect(events[1]).toHaveTextContent("Initiated → Submitted");
  expect(events[1]).toHaveTextContent("Reference STUB-0001");
  expect(events[2]).toHaveTextContent("Status check");
  expect(events[2]).toHaveTextContent("Confirmation CRA-77881");
  expect(screen.getAllByText("CRA-77881").length).toBeGreaterThan(0);
  expect(screen.getByRole("link", { name: "Journal 42" })).toHaveAttribute(
    "href",
    "/o/org-1/accounting/journals/j-1",
  );
  expect(screen.queryByRole("heading", { name: "Actions" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Download receipt (PDF)" }));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("https://files.example/receipt.pdf"));
  await expectNoAxeViolations(container);
});

it("cancel with a confirm dialog and a reason", async () => {
  const calls = serve((url, method) => {
    if (method === "POST")
      return {
        body: paymentDetail({
          status: "cancelled",
          can: {
            approve: false,
            cancel: false,
            send: false,
            retry: true,
            download_bank_file: false,
            confirm_bank: false,
          },
        }),
      };
    return { body: paymentDetail() };
  });
  renderWithIntl(<PaymentDetailScreen org="org-1" id={PAY_ID} />);
  await userEvent.click(await screen.findByRole("button", { name: "Cancel payment" }));
  const dialog = screen.getByRole("dialog", { name: "Cancel payment" });
  expect(dialog).toHaveTextContent("Nothing has been posted, so nothing is reversed.");
  await userEvent.type(within(dialog).getByLabelText("Reason (optional)"), "Paid on the CRA site");
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel this payment" }));
  await screen.findByText("Payment cancelled.");
  expect(calls.find((c) => c.method === "POST")).toMatchObject({
    url: `${BASE}/payments/${PAY_ID}/cancel`,
    body: { reason: "Paid on the CRA site" },
  });
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

it("failed: the reason, the assisted next step, retry opens the new attempt", async () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  serve((url, method) => {
    if (method === "POST")
      return {
        status: 201,
        body: {
          created: true,
          send_error: null,
          payment: paymentDetail({ id: "new-1", attempt_no: 2 }),
        },
      };
    return {
      body: paymentDetail({
        status: "failed",
        failure_reason: "Rejected by the sandbox (forced outcome).",
        next_step: { route: "assisted", ...obligationDetail().assisted },
        can: {
          approve: false,
          cancel: false,
          send: false,
          retry: true,
          download_bank_file: false,
          confirm_bank: false,
        },
      }),
    };
  });
  renderWithIntl(<PaymentDetailScreen org="org-1" id={PAY_ID} />);
  expect(
    await screen.findByText("Why it failed: Rejected by the sandbox (forced outcome)."),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Open the agency's payment site" })).toHaveAttribute(
    "target",
    "_blank",
  );
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("/o/org-1/tax/payments/new-1"));
});

it("bank-file route: download link and confirm with the bank's reference", async () => {
  const calls = serve((url, method) => {
    if (method === "POST")
      return {
        body: paymentDetail({
          status: "confirmed",
          confirmation_no: "RBC-778",
          route: "bank_file",
          can: {
            approve: false,
            cancel: false,
            send: false,
            retry: false,
            download_bank_file: false,
            confirm_bank: false,
          },
        }),
      };
    return {
      body: paymentDetail({
        route: "bank_file",
        route_label: "Bank bill-payment file",
        can: {
          approve: false,
          cancel: false,
          send: false,
          retry: false,
          download_bank_file: true,
          confirm_bank: true,
        },
      }),
    };
  });
  renderWithIntl(<PaymentDetailScreen org="org-1" id={PAY_ID} />);
  expect(await screen.findByRole("link", { name: "Download bill-payment file" })).toHaveAttribute(
    "href",
    `${BASE}/payments/${PAY_ID}/bank-file`,
  );
  await userEvent.type(screen.getByLabelText("Bank's reference"), "RBC-778");
  await userEvent.click(screen.getByRole("button", { name: "Confirm the bank processed it" }));
  await screen.findByText("Payment confirmed.");
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ bank_reference: "RBC-778" });
});

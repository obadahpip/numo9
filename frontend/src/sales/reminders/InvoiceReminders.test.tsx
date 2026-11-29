import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { INVOICE_ID, ORG, invoiceReminders } from "./fixtures";
import { InvoiceReminders } from "./InvoiceReminders";

/**
 * D-07-T11 — an invoice's reminders: the log shows each reminder sent or skipped with the reason,
 * the steps with their days; Pause / Resume and Mark as disputed / Resolve change the state.
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const calls: { url: string; body: unknown }[] = [];
  let state = invoiceReminders();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, body });
        if (url.endsWith("/reminders/pause")) {
          const paused = (body as { paused: boolean }).paused;
          state = { ...state, paused, eligible: !paused, reason: paused ? "paused" : "" };
        } else if (url.endsWith("/dispute")) {
          const { disputed, reason } = body as { disputed: boolean; reason: string };
          if (disputed && !reason.trim())
            return {
              status: 400,
              body: {
                code: "sales.dispute.reason_required",
                detail: "Say what the customer disputes.",
              },
            };
          state = {
            ...state,
            disputed,
            dispute_reason: disputed ? reason : "",
            disputed_at: disputed ? "2026-07-16T15:00:00Z" : null,
            eligible: !disputed,
            reason: disputed ? "disputed" : "",
          };
        }
        return { body: state };
      }),
    ),
  );
  return calls;
}

it("shows the log with sent and skipped reminders and their reasons", async () => {
  serve();
  renderWithIntl(<InvoiceReminders org={ORG} invoice={{ id: INVOICE_ID, status: "sent" }} />);
  const log = await screen.findByRole("table", { name: "Reminder log" });
  const rows = within(log).getAllByRole("row");
  expect(rows[1]).toHaveTextContent("7 days before the due date");
  expect(rows[1]).toHaveTextContent("Sent");
  expect(rows[1]).toHaveTextContent("ap@mapledental.ca");
  expect(rows[2]).toHaveTextContent("Skipped: less than the step's minimum is owing");
  expect(screen.getByText("Reminders go out for $1,130.00 still owing.")).toBeVisible();
  const steps = screen.getByRole("table", { name: "Schedule for this invoice" });
  expect(within(steps).getByText("Upcoming")).toBeVisible();
});

it("pauses, resumes and records a dispute", async () => {
  const calls = serve();
  renderWithIntl(<InvoiceReminders org={ORG} invoice={{ id: INVOICE_ID, status: "sent" }} />);
  await userEvent.click(await screen.findByRole("button", { name: "Pause reminders" }));
  expect(await screen.findByText("Reminders paused")).toBeVisible();
  expect(
    screen.getByText("No reminders go out: reminders are paused for this invoice"),
  ).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Resume reminders" }));
  expect(await screen.findByRole("button", { name: "Pause reminders" })).toBeVisible();

  await userEvent.click(screen.getByRole("button", { name: "Mark as disputed" }));
  await userEvent.click(screen.getByRole("button", { name: "Save dispute" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Say what the customer disputes.");
  await userEvent.type(
    screen.getByRole("textbox", { name: "What does the customer dispute?" }),
    "Two chairs damaged",
  );
  await userEvent.click(screen.getByRole("button", { name: "Save dispute" }));
  expect(await screen.findByText("Disputed")).toBeVisible();
  expect(screen.getByText(/Disputed since .*: Two chairs damaged/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Resolve dispute" }));
  expect(await screen.findByRole("button", { name: "Mark as disputed" })).toBeVisible();
  expect(calls.filter((c) => c.url.endsWith("/dispute")).map((c) => c.body)).toEqual([
    { disputed: true, reason: "" },
    { disputed: true, reason: "Two chairs damaged" },
    { disputed: false, reason: "" },
  ]);
});

it("shows nothing for a draft", () => {
  serve();
  const { container } = renderWithIntl(
    <InvoiceReminders org={ORG} invoice={{ id: INVOICE_ID, status: "draft" }} />,
  );
  expect(container).toBeEmptyDOMElement();
});

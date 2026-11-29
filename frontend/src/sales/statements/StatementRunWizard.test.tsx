import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { RunInput, StatementRun } from "./api";
import { StatementRunWizard } from "./StatementRunWizard";

/**
 * D-07-T12 — the statement run wizard: choose customers (or everyone with a balance), preview who
 * gets one and why not, send; a large run is followed until the background job ends.
 */
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const ORG = "acme";
const RUN = "5e5e5e5e-0000-4000-8000-000000000001";
const customers = [
  { id: "c1", display_name: "Maple Dental", number: "C-0001" },
  { id: "c2", display_name: "Birch Bakery", number: "C-0002" },
  { id: "c3", display_name: "Cedar Café", number: "C-0003" },
];

function run(over: Partial<StatementRun> = {}): StatementRun {
  return {
    id: RUN,
    kind: "outstanding",
    as_at: "2026-07-31",
    period_start: null,
    contacts: [],
    include_zero: false,
    status: "draft",
    status_label: "Draft",
    sent_count: 0,
    skipped_count: 0,
    failed_count: 0,
    job: null,
    run_at: null,
    created_at: "2026-07-31T12:00:00Z",
    ready_count: 2,
    preview: [
      {
        contact: "c1",
        name: "Maple Dental",
        currency: "CAD",
        amount_due: "1130.00",
        recipients: ["ap@mapledental.ca"],
        status: "ready",
      },
      {
        contact: "c2",
        name: "Birch Bakery",
        currency: "CAD",
        amount_due: "42.00",
        recipients: ["ap@birch.ca"],
        status: "ready",
      },
      {
        contact: "c3",
        name: "Cedar Café",
        currency: "CAD",
        amount_due: "15.00",
        recipients: [],
        status: "skipped",
        reason: "no_recipient",
      },
    ],
    ...over,
  };
}

function serve(sendAnswer: () => { status: number; body: StatementRun }, polled?: StatementRun) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (url.includes("/contacts?")) return { body: { results: customers, count: 3 } };
        if (url.endsWith("/send")) return sendAnswer();
        if (method === "POST") return { status: 201, body: run() };
        return { body: polled ?? run() };
      }),
    ),
  );
  return calls;
}

const sentRun = (count: number) =>
  run({
    status: "done",
    sent_count: count,
    skipped_count: 1,
    results: [
      {
        contact: "c1",
        name: "Maple Dental",
        currency: "CAD",
        status: "sent",
        amount_due: "1130.00",
      },
    ],
  });

it("chooses customers, previews who gets one and why not, and sends", async () => {
  const calls = serve(() => ({ status: 200, body: sentRun(2) }));
  renderWithIntl(<StatementRunWizard org={ORG} />);
  await userEvent.click(screen.getByRole("radio", { name: "The customers I choose" }));
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Choose at least one customer.");
  await userEvent.type(await screen.findByRole("searchbox", { name: "Find a customer" }), "a");
  await userEvent.click(screen.getByRole("button", { name: "Select all shown" }));
  expect(screen.getByText("3 customers chosen")).toBeVisible();
  await userEvent.click(screen.getByRole("checkbox", { name: "Cedar Café" }));
  expect(screen.getByText("2 customers chosen")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));

  expect(await screen.findByText("2 statements ready to send, 1 skipped.")).toBeVisible();
  const table = screen.getByRole("table", { name: "Who gets a statement" });
  expect(within(table).getByText("Skipped: nobody is marked for emails")).toBeVisible();
  expect(within(table).getByText("$1,130.00")).toBeVisible();
  const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/statement-runs"))!;
  expect((created.body as RunInput).contacts).toEqual(["c1", "c2"]);

  await userEvent.click(screen.getByRole("button", { name: "Send 2 statements" }));
  expect(await screen.findByText("2 statements sent, 1 skipped, none failed.")).toBeVisible();
});

it("follows a large run in the background until it ends", async () => {
  serve(() => ({ status: 202, body: run({ status: "running", job: "j1" }) }), sentRun(50));
  renderWithIntl(<StatementRunWizard org={ORG} />);
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));
  await userEvent.click(await screen.findByRole("button", { name: "Send 2 statements" }));
  expect(await screen.findByText(/Sending in the background/)).toBeVisible();
  expect(
    await screen.findByText("50 statements sent, 1 skipped, none failed.", {}, { timeout: 4000 }),
  ).toBeVisible();
});

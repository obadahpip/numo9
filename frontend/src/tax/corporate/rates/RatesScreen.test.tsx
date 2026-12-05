import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../../packages/ui/src/test/axe";

import type { Proposal, RateRow } from "./api";
import { RatesScreen } from "./RatesScreen";

/**
 * G-08-T17 — rates admin: rows with effective dates; the platform owner adds a row effective next
 * year (the open row ends the day before) and sees an overlap refused under its field; proposals
 * accepted / rejected with a reason; an organisation proposes an override.
 */
afterEach(() => vi.unstubAllGlobals());

export function rate(values: Partial<RateRow> = {}): RateRow {
  return {
    id: 20,
    jurisdiction: "ON",
    jurisdiction_label: "Ontario",
    rate_type: "small_business",
    rate_type_label: "Small business rate",
    rate: "3.2",
    business_limit: "500000.00",
    effective_from: "2026-01-01",
    effective_to: "2026-06-30",
    source: "KPMG CCPC rates 2026",
    note: "",
    client_confirmed: false,
    ...values,
  };
}

const PROPOSAL: Proposal = {
  id: "p-1",
  organisation: "Maple & Pine Supply Co.",
  practice: "Tremblay CPA",
  jurisdiction: "QC",
  rate_type: "small_business",
  rate: "2.2",
  business_limit: "500000.00",
  effective_from: "2026-05-01",
  effective_to: null,
  note: "Quebec 4 May 2026",
  status: "pending",
  status_label: "Pending",
  proposed_by: "L. Tremblay",
  created_at: "2026-12-01T10:00:00Z",
  decided_at: null,
  decision_note: "",
};

const ROWS = [
  rate(),
  rate({ id: 21, rate: "2.2", effective_from: "2026-07-01", effective_to: null }),
];

function serve(
  handler: (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined,
) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        return handler(url, init) ?? { body: {} };
      }),
    ),
  );
  return calls;
}

it("platform: rows with dates; add a rate next year; overlap refused under its field", async () => {
  const user = userEvent.setup();
  let added = false;
  const calls = serve((url, init) => {
    if (url.pathname.endsWith("/corporate-rate-proposals"))
      return { body: { proposals: [PROPOSAL] } };
    if (url.pathname.endsWith("/corporate-rates") && init?.method === "POST") {
      const body = JSON.parse(String(init.body)) as { effective_from: string };
      if (body.effective_from === "2026-06-01") {
        return {
          status: 400,
          body: { effective_from: ["This period overlaps the rate in force from 2026-01-01."] },
        };
      }
      added = true;
      return {
        status: 201,
        body: rate({ id: 30, rate: "2", effective_from: "2027-01-01", effective_to: null }),
      };
    }
    if (url.pathname.endsWith("/corporate-rates")) {
      const rows = added
        ? [
            ROWS[0],
            { ...ROWS[1], effective_to: "2026-12-31" },
            rate({ id: 30, rate: "2", effective_from: "2027-01-01", effective_to: null }),
          ]
        : ROWS;
      return { body: { rates: rows, pending_proposals: 1 } };
    }
    return undefined;
  });
  const { container } = renderWithIntl(<RatesScreen mode="platform" />);
  const table = await screen.findByTestId("rates-table");
  const july = within(table).getByRole("row", { name: /2\.2 %/ });
  expect(july).toHaveTextContent("1 Jul 2026");
  expect(july).toHaveTextContent("Open");
  await expectNoAxeViolations(container);
  const form = screen.getByTestId("rate-form");
  await user.type(within(form).getByLabelText("Rate (%)"), "2");
  await user.type(within(form).getByLabelText("Business limit (small business only)"), "500000");
  const from = within(form).getByLabelText("Effective from");
  await user.type(from, "2026-06-01");
  await user.click(within(form).getByRole("button", { name: "Add rate" }));
  expect(await within(form).findByText(/overlaps the rate in force/)).toBeInTheDocument();
  expect(from).toHaveAttribute("aria-invalid", "true");
  await user.clear(from);
  await user.type(from, "2027-01-01");
  await user.click(within(form).getByRole("button", { name: "Add rate" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Rate added: ON 2 % from 1 Jan 2027.",
  );
  expect(
    within(screen.getByTestId("rates-table")).getByRole("row", { name: /2\.2 %/ }),
  ).toHaveTextContent("31 Dec 2026");
  const posted = calls.filter((c) => c.method === "POST").map((c) => c.body);
  expect(posted[1]).toMatchObject({
    jurisdiction: "ON",
    rate_type: "small_business",
    rate: "2",
    business_limit: "500000",
    effective_from: "2027-01-01",
    effective_to: null,
    end_previous: true,
  });
});

it("platform: accept or reject a proposal (reason required)", async () => {
  const user = userEvent.setup();
  const calls = serve((url) => {
    if (url.pathname.endsWith("/decide")) return { body: { ...PROPOSAL, status: "rejected" } };
    if (url.pathname.endsWith("/corporate-rate-proposals"))
      return { body: { proposals: [PROPOSAL] } };
    if (url.pathname.endsWith("/corporate-rates"))
      return { body: { rates: ROWS, pending_proposals: 1 } };
    return undefined;
  });
  renderWithIntl(<RatesScreen mode="platform" />);
  const list = await screen.findByTestId("rate-proposals");
  expect(
    await within(list).findByText(/QC small_business 2\.2 % from 1 May 2026/),
  ).toBeInTheDocument();
  const reject = within(list).getByRole("button", { name: "Reject" });
  expect(reject).toBeDisabled();
  await user.type(within(list).getByLabelText("Reason for rejecting"), "Not enacted");
  await user.click(reject);
  await user.click(within(list).getByRole("button", { name: "Accept" }));
  const decisions = calls.filter((c) => c.url.pathname.endsWith("/decide")).map((c) => c.body);
  expect(decisions).toEqual([
    { accept: false, note: "Not enacted" },
    { accept: true, note: "" },
  ]);
});

it("organisation: read-only rows and a proposal", async () => {
  const user = userEvent.setup();
  const calls = serve((url, init) => {
    if (url.pathname.endsWith("/rates/proposals")) return { status: 201, body: PROPOSAL };
    if (url.pathname.endsWith("/rates"))
      return { body: { rates: ROWS, proposals: init ? [] : [] } };
    return undefined;
  });
  renderWithIntl(<RatesScreen mode="organisation" org="acme" />);
  await screen.findByTestId("rates-table");
  expect(screen.queryByRole("button", { name: /Mark the/ })).not.toBeInTheDocument();
  const form = screen.getByTestId("rate-form");
  expect(within(form).getByRole("heading", { name: "Propose an override" })).toBeInTheDocument();
  expect(within(form).queryByLabelText("End the open rate the day before")).not.toBeInTheDocument();
  await user.type(within(form).getByLabelText("Rate (%)"), "2.2");
  await user.type(within(form).getByLabelText("Effective from"), "2026-05-01");
  await user.type(within(form).getByLabelText("Why (the source of the rate)"), "Quebec 4 May 2026");
  await user.click(within(form).getByRole("button", { name: "Send proposal" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Proposal sent to the platform owner.",
  );
  const sent = calls.find((c) => c.method === "POST");
  expect(sent?.url.pathname).toBe("/api/v1/o/acme/tax/corporate/rates/proposals");
  expect(sent?.body).not.toHaveProperty("end_previous");
});

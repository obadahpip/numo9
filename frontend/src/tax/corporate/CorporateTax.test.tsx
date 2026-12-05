import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { GATED } from "@/sales/credit-notes/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { CorporateTax } from "./CorporateTax";
import { EMPTY, ORG, YEAR, computation, confirmed, stale } from "./fixtures";
import { allocationTotal } from "./InputDialogs";

/**
 * G-08-T15 — the computation waterfall: eight steps each with its source link, the input chips,
 * the estimate / confirmed label, the out-of-date banner with Recompute, the loss to apply sent
 * to compute, the empty state, 402 / 404.
 */
afterEach(() => vi.unstubAllGlobals());

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

function serve(handler?: Handler, first: unknown = computation()) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        return handler?.(url, init) ?? { body: first };
      }),
    ),
  );
  return calls;
}

it("shows the eight sourced steps, the chips and the estimate label", async () => {
  serve();
  const { container } = renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  expect(
    await screen.findByRole("heading", { level: 1, name: /Corporate tax — tax year ending/ }),
  ).toBeInTheDocument();
  expect(screen.getByText("Tax book")).toBeInTheDocument();
  expect(screen.getByTestId("corporate-label")).toHaveTextContent("Estimate for accountant review");
  expect(screen.getByTestId("corporate-step-1")).toHaveTextContent("$180,000.00");
  expect(screen.getByTestId("corporate-step-3")).toHaveTextContent("$178,500.00");
  expect(screen.getByTestId("corporate-step-4")).toHaveTextContent("($8,500.00)");
  expect(screen.getByTestId("corporate-taxable")).toHaveTextContent("$170,000.00");
  expect(screen.getByTestId("corporate-step-5")).toHaveTextContent("$15,300.00");
  expect(screen.getByTestId("corporate-step-6")).toHaveTextContent("$4,583.01");
  expect(screen.getByTestId("corporate-step-7")).toHaveTextContent("$1,883.01");
  expect(screen.getByTestId("corporate-step-8")).toHaveTextContent(
    "Quarterly, 4 × about $4,970.75",
  );
  // Each step links to its source.
  const waterfall = screen.getByTestId("corporate-waterfall");
  expect(within(waterfall).getByRole("link", { name: "Profit and loss" })).toHaveAttribute(
    "href",
    `/o/${ORG}/reports/profit_and_loss?date_from=2026-01-01&date_to=2026-12-31&book=accounting`,
  );
  expect(
    within(waterfall).getAllByRole("link", { name: "Schedule 1 reconciliation" }),
  ).toHaveLength(2);
  expect(within(waterfall).getByRole("link", { name: "Journal 7" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j-amort`,
  );
  expect(within(waterfall).getByRole("link", { name: "Loss carry-forwards" })).toHaveAttribute(
    "href",
    `/o/${ORG}/tax/cca/${YEAR}`,
  );
  expect(within(waterfall).getAllByRole("link", { name: "Rates" })).toHaveLength(2);
  expect(screen.getByText("3.2 % from 1 Jan 2026 to 30 Jun 2026 (181 days)")).toBeInTheDocument();
  const chips = screen.getByTestId("corporate-inputs");
  for (const text of [
    "CCPC: Yes",
    "Business limit share 100.00 %",
    "ON 100.00 %",
    "Instalments paid $18,000.00",
  ]) {
    expect(within(chips).getByRole("button", { name: text })).toBeInTheDocument();
  }
  expect(screen.getByTestId("corporate-disclaimer")).toHaveTextContent(
    "Numo9 is accounting software; it does not give tax advice.",
  );
  await expectNoAxeViolations(container);
});

it("sends the loss to apply and shows the new version", async () => {
  const user = userEvent.setup();
  const calls = serve((url, init) =>
    init?.method === "POST" ? { body: computation({ loss_to_apply: "500.00" }) } : undefined,
  );
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  const field = await screen.findByLabelText("Loss to apply");
  await user.type(field, "500");
  await user.click(screen.getByRole("button", { name: "Apply" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Computed: version 1.");
  const post = calls.find((c) => c.method === "POST");
  expect(post?.url.pathname).toBe(`/api/v1/o/${ORG}/tax/corporate/${YEAR}/compute`);
  expect(post?.body).toEqual({ loss_to_apply: "500.00" });
});

it("an out-of-date computation says why and recomputes", async () => {
  const user = userEvent.setup();
  const calls = serve(
    (url, init) => (init?.method === "POST" ? { body: computation() } : undefined),
    stale(),
  );
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  const banner = await screen.findByTestId("corporate-stale");
  expect(banner).toHaveTextContent("Out of date — the books changed after version 1.");
  expect(banner).toHaveTextContent("Journals were posted, reversed or changed.");
  expect(banner).toHaveTextContent("The CCA claim was saved, posted or reopened.");
  await user.click(within(banner).getByRole("button", { name: "Recompute" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Computed");
  expect(screen.queryByTestId("corporate-stale")).not.toBeInTheDocument();
  expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
});

it("a confirmed computation names who confirmed it", async () => {
  serve(undefined, confirmed());
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  expect(await screen.findByTestId("corporate-label")).toHaveTextContent(
    "Confirmed by L. Tremblay on 5 Dec 2026",
  );
});

it("a year never computed offers Compute; 404 and 402", async () => {
  const user = userEvent.setup();
  serve((url, init) => (init?.method === "POST" ? { body: computation() } : undefined), EMPTY);
  renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  expect(
    await screen.findByText("The 2026 corporate tax hasn't been computed yet."),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Compute" }));
  expect(await screen.findByTestId("corporate-step-3")).toHaveTextContent("$178,500.00");
  vi.unstubAllGlobals();
  serve(() => ({ status: 404, body: { detail: "Not found." } }));
  const missing = renderWithIntl(<CorporateTax org={ORG} year={1999} />);
  expect(
    await within(missing.container).findByText(/There is nothing to compute for the tax year 1999/),
  ).toBeInTheDocument();
  vi.unstubAllGlobals();
  serve(() => ({ status: 402, body: GATED }));
  const gated = renderWithIntl(<CorporateTax org={ORG} year={YEAR} />);
  expect(await within(gated.container).findByRole("heading", { level: 1 })).toBeInTheDocument();
});

it("the allocation total is exact", () => {
  expect(allocationTotal([{ percent: "33.33" }, { percent: "33.33" }, { percent: "33.34" }])).toBe(
    "100.00",
  );
  expect(allocationTotal([{ percent: "70" }, { percent: "25" }])).toBe("95.00");
});

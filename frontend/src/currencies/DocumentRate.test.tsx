import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { DocumentRate } from "./DocumentRate";

/**
 * R-01-T10 — the exchange-rate line of document headers (invoice, bill, bank account): the
 * resolved rate's label, the prior-business-day hint, the "no rate" prompt; Change saves the
 * day's rate (with a reason) or hands a document rate to the screen.
 */
const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";

const RESOLVED = {
  rate: "1.3684",
  from: "USD",
  to: "CAD",
  date: "2026-11-03",
  rate_date: "2026-11-03",
  source: "feed",
  provider: "boc",
  is_fallback: false,
  label: "1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)",
};

afterEach(() => vi.unstubAllGlobals());

function serve(answers: { status?: number; body: unknown }[]) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  let resolves = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        if (url.includes("/exchange-rates/resolve")) {
          const answer = answers[Math.min(resolves, answers.length - 1)]!;
          resolves += 1;
          return answer;
        }
        if (url.endsWith("/exchange-rates") && method === "POST") return { status: 201, body: {} };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

it("shows nothing and asks nothing for the base currency", () => {
  const calls = serve([{ body: RESOLVED }]);
  const { container } = renderWithIntl(<DocumentRate org={ORG} currency="CAD" date="2026-11-03" />);
  expect(container.querySelector("[data-document-rate]")).toBeNull();
  expect(calls).toHaveLength(0);
});

it("shows the resolved rate of the document date", async () => {
  const calls = serve([{ body: RESOLVED }]);
  const { container } = renderWithIntl(<DocumentRate org={ORG} currency="usd" date="2026-11-03" />);
  const group = await screen.findByRole("group", { name: "Exchange rate" });
  expect(await within(group).findByText(RESOLVED.label)).toBeVisible();
  expect(within(group).getByRole("button", { name: "Change the USD rate" })).toBeVisible();
  expect(calls[0]!.url).toBe(
    `/api/v1/o/${ORG}/exchange-rates/resolve?currency=USD&date=2026-11-03`,
  );
  await expectNoAxeViolations(container);
});

it("explains a prior-business-day rate and prompts when there is none", async () => {
  serve([{ body: { ...RESOLVED, date: "2026-11-08", is_fallback: true } }]);
  renderWithIntl(<DocumentRate org={ORG} currency="USD" date="2026-11-08" />);
  expect(await screen.findByText(/prior business day's is used/)).toBeVisible();
});

it("prompts for a rate when none is known, and saves the day's rate with a reason", async () => {
  const user = userEvent.setup();
  const calls = serve([
    { status: 404, body: { code: "currencies.rate.missing" } },
    {
      body: {
        ...RESOLVED,
        source: "manual",
        rate: "1.36",
        label: "1 USD = 1.36 CAD (entered rate, Nov 3, 2026)",
      },
    },
  ]);
  renderWithIntl(<DocumentRate org={ORG} currency="USD" date="2026-11-03" />);
  expect(
    await screen.findByText("There's no USD rate for 2026-11-03. Enter the rate to use."),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Change the USD rate" }));
  const dialog = await screen.findByRole("dialog", { name: "USD rate for 2026-11-03" });
  await user.type(within(dialog).getByLabelText("1 USD = ? CAD"), "1.36");
  await user.click(within(dialog).getByRole("button", { name: "Use this rate" }));
  expect(within(dialog).getByText("Say why this rate replaces the published one.")).toBeVisible();
  await user.type(within(dialog).getByLabelText("Reason"), "Bank statement");
  await user.click(within(dialog).getByRole("button", { name: "Use this rate" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
    currency: "USD",
    to: "CAD",
    date: "2026-11-03",
    rate: "1.36",
    reason: "Bank statement",
  });
  expect(await screen.findByText("1 USD = 1.36 CAD (entered rate, Nov 3, 2026)")).toBeVisible();
});

it("hands a document's own rate to the screen", async () => {
  const user = userEvent.setup();
  serve([{ body: RESOLVED }]);
  const onRateChange = vi.fn();
  renderWithIntl(
    <DocumentRate org={ORG} currency="USD" date="2026-11-03" onRateChange={onRateChange} />,
  );
  await screen.findByText(RESOLVED.label);
  await user.click(screen.getByRole("button", { name: "Change the USD rate" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText("This rate is used for this document only.")).toBeVisible();
  const field = within(dialog).getByLabelText("1 USD = ? CAD");
  await user.clear(field);
  await user.type(field, "1,37");
  await user.click(within(dialog).getByRole("button", { name: "Use this rate" }));
  expect(onRateChange).toHaveBeenCalledWith("1.37");
});

it("read-only documents show the rate without Change", async () => {
  serve([{ body: RESOLVED }]);
  renderWithIntl(<DocumentRate org={ORG} currency="USD" date="2026-11-03" readOnly />);
  await screen.findByText(RESOLVED.label);
  expect(screen.queryByRole("button", { name: /Change/ })).toBeNull();
});

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { CurrenciesPayload, HistoryPayload } from "./api";
import { parseRate } from "./api";
import { CurrenciesScreen } from "./CurrenciesScreen";

/**
 * R-01-T09 — Settings → Currencies: base currency and its lock, the enabled currencies with
 * their latest rate, the rate history (chart + table) and the override dialog (reason required);
 * the entered rate shows in the history.
 */
const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";

const USD_LATEST = {
  rate: "1.3684",
  from: "USD",
  to: "CAD",
  date: "2026-11-03",
  rate_date: "2026-11-03",
  source: "feed" as const,
  provider: "boc",
  is_fallback: false,
  label: "1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)",
};

function payload(over: Partial<CurrenciesPayload> = {}): CurrenciesPayload {
  return {
    base_currency: "CAD",
    base_locked: true,
    first_posting_date: "2026-01-15",
    results: [
      { code: "USD", name: "US Dollar", decimals: 2, is_enabled: true, latest_rate: USD_LATEST },
    ],
    available: [
      { code: "CAD", name: "Canadian Dollar", decimals: 2 },
      { code: "EUR", name: "Euro", decimals: 2 },
      { code: "USD", name: "US Dollar", decimals: 2 },
    ],
    ...over,
  };
}

function history(withOverride: boolean): HistoryPayload {
  return {
    currency: "USD",
    to: "CAD",
    date_from: "2026-08-05",
    date_to: "2026-11-03",
    results: [
      { date: "2026-11-02", feed_rate: "1.3695", override: null, rate: "1.3695" },
      {
        date: "2026-11-03",
        feed_rate: "1.3684",
        override: withOverride
          ? {
              id: "r-1",
              date: "2026-11-03",
              from: "USD",
              to: "CAD",
              rate: "1.36",
              source: "manual",
              reason: "Bank statement",
              created_at: "2026-11-03T20:00:00Z",
            }
          : null,
        rate: withOverride ? "1.36" : "1.3684",
      },
    ],
  };
}

afterEach(() => vi.unstubAllGlobals());

function serve(state: { override: boolean; data?: CurrenciesPayload }) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (url.includes("/exchange-rates?")) return { body: history(state.override) };
        if (url.endsWith("/exchange-rates") && method === "POST") {
          if (!body.reason) return { status: 400, body: { code: "x", reason: ["Say why."] } };
          state.override = true;
          return { status: 201, body: history(true).results[1]!.override };
        }
        if (url.includes("/currencies")) return { body: state.data ?? payload() };
        return { status: 404, body: {} };
      }),
    ),
  );
  return calls;
}

it("shows the base currency lock, the currencies and the rate history", async () => {
  serve({ override: true });
  const { container } = renderWithIntl(<CurrenciesScreen org={ORG} canManage />);
  expect(await screen.findByText("CAD — Canadian Dollar")).toBeVisible();
  expect(screen.getByText(/Locked: the first journal was posted on/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Change base currency" })).toBeNull();
  const table = screen.getByRole("table", { name: "Foreign currencies" });
  const usd = within(table).getByRole("row", { name: /USD/ });
  expect(within(usd).getByText(USD_LATEST.label)).toBeVisible();
  expect(within(usd).getByRole("switch", { name: "USD turned on" })).toBeChecked();
  const days = await screen.findByRole("table", { name: "USD to CAD rates by day" });
  const entered = within(days).getAllByRole("row")[1]!;
  expect(within(entered).getByText("Entered")).toBeVisible();
  expect(within(entered).getByRole("button", { name: /Remove the rate of/ })).toBeVisible();
  expect(screen.getByRole("img", { name: "USD to CAD, last 90 days" })).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("enters a rate with a reason; the history shows it", async () => {
  const user = userEvent.setup();
  const calls = serve({ override: false });
  renderWithIntl(<CurrenciesScreen org={ORG} canManage />);
  await screen.findByRole("table", { name: "USD to CAD rates by day" });
  await user.click(screen.getByRole("button", { name: "Enter a rate" }));
  const dialog = await screen.findByRole("dialog", { name: "Enter the USD rate for a day" });
  await user.type(within(dialog).getByLabelText("1 USD = ? CAD"), "1,36");
  await user.click(within(dialog).getByRole("button", { name: "Save rate" }));
  expect(within(dialog).getByText("Say why this rate replaces the published one.")).toBeVisible();
  await user.type(within(dialog).getByLabelText("Reason"), "Bank statement");
  await user.click(within(dialog).getByRole("button", { name: "Save rate" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const posted = calls.find((c) => c.method === "POST" && c.url.endsWith("/exchange-rates"));
  expect(posted?.body).toMatchObject({
    currency: "USD",
    to: "CAD",
    rate: "1.36",
    reason: "Bank statement",
  });
  expect(await screen.findByText(/Rate of .* saved\./)).toBeVisible();
  const days = screen.getByRole("table", { name: "USD to CAD rates by day" });
  expect(await within(days).findByText("Entered")).toBeVisible();
});

it("an empty organisation teaches, offers the base change before any posting", async () => {
  serve({
    override: false,
    data: payload({ results: [], base_locked: false, first_posting_date: null }),
  });
  renderWithIntl(<CurrenciesScreen org={ORG} canManage />);
  expect(await screen.findByText("No foreign currencies yet")).toBeVisible();
  expect(screen.getByText("You can change it until the first journal is posted.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Change base currency" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Turn on" })).toBeDisabled();
});

it("read-only people see rates but no actions", async () => {
  serve({ override: true });
  renderWithIntl(<CurrenciesScreen org={ORG} canManage={false} />);
  await screen.findByRole("table", { name: "USD to CAD rates by day" });
  expect(screen.queryByRole("button", { name: "Enter a rate" })).toBeNull();
  expect(screen.queryByRole("button", { name: /Remove the rate of/ })).toBeNull();
  expect(screen.getByRole("switch", { name: "USD turned on" })).toBeDisabled();
});

it("parses rates typed with a comma or a dot", () => {
  expect(parseRate("1,3684")).toBe("1.3684");
  expect(parseRate(" 1.36 ")).toBe("1.36");
  expect(parseRate("0")).toBeNull();
  expect(parseRate("abc")).toBeNull();
});

it("turns on the document option 'always show the currency code' (R-02-T09)", async () => {
  const user = userEvent.setup();
  const calls = serve({ override: false, data: payload({ show_currency_code: false }) });
  const { container } = renderWithIntl(<CurrenciesScreen org={ORG} canManage />);
  const option = await screen.findByRole("switch", { name: "Always show the currency code" });
  expect(option).not.toBeChecked();
  expect(screen.getByText(/Amounts print as “CAD 1,000.00”/)).toBeVisible();
  await user.click(option);
  await waitFor(() => expect(option).toBeChecked());
  expect(calls.find((c) => c.method === "PATCH")).toMatchObject({
    url: `/api/v1/o/${ORG}/currencies`,
    body: { show_currency_code: true },
  });
  expect(screen.getByText("Documents will show the currency code.")).toBeVisible();
  await expectNoAxeViolations(container);
});

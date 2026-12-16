// Y-02-T08 / Y-02-T09: Bank accounts and an account's transactions through the real routes
// (RNTL + MSW): Petty Cash −994.17 → "Negative" badge + explanation; a credit card owed is not
// "negative"; no account → set-up prompt opening the web; the transactions list (FlashList):
// filters sent to the register (money in/out, unreconciled, date range), infinite scroll
// (offset paging), a line → transaction detail.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import { Linking } from "react-native";

import { rangeDates } from "@/features/banking";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import {
  bankAccountsEndpoint,
  CHEQUING,
  PETTY,
  registerEndpoint,
  VISA,
} from "@/test/fixtures/banking";

const birch = organisation();

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
});

async function open(initialUrl: string, ...handlers: Parameters<typeof server.use>) {
  server.use(...shellEndpoints({ organisations: [birch] }), ...handlers);
  const { session } = await signedInSession();
  return renderApp({ session, initialUrl });
}

test("T08: every account with its balance; Petty Cash −994.17 is flagged and explained", async () => {
  const app = await open("/banking", bankAccountsEndpoint([CHEQUING, PETTY, VISA]));
  const petty = await screen.findByTestId("bank-account-row-bank-petty", {}, { timeout: 5000 });
  expect(within(petty).getByText("-$994.17")).toBeTruthy();
  expect(within(petty).getByTestId("bank-account-negative-bank-petty")).toHaveTextContent(
    "Negative",
  );
  expect(petty.props.accessibilityLabel).toContain("Negative");
  const why = screen.getByTestId("bank-negative-explanation-bank-petty");
  expect(within(why).getByText("Petty Cash is below zero: -$994.17")).toBeTruthy();
  expect(within(why).getByText(/Cash on hand can’t be negative/)).toBeTruthy();

  // A credit card that is owed reads "Owed", not negative; chequing has no badge.
  const visa = screen.getByTestId("bank-account-row-bank-visa");
  expect(within(visa).getByText("Owed")).toBeTruthy();
  expect(screen.queryByTestId("bank-account-negative-bank-visa")).toBeNull();
  expect(screen.queryByTestId("bank-account-negative-bank-chq")).toBeNull();
  expect(screen.queryByTestId("bank-negative-explanation-bank-chq")).toBeNull();

  // Spend money from here.
  await fireEvent.press(screen.getByTestId("bank-spend"));
  await waitFor(() => expect(app.getPathname()).toBe("/spend-money"), { timeout: 5000 });
}, 30_000);

test("T08: no bank account → set-up prompt that opens the web", async () => {
  const openURL = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
  await open("/banking", bankAccountsEndpoint([]));
  const empty = await screen.findByTestId("bank-accounts-empty", {}, { timeout: 5000 });
  expect(within(empty).getByText("No bank account yet")).toBeTruthy();
  await fireEvent.press(within(empty).getByRole("button", { name: "Set up on the web" }));
  expect(openURL).toHaveBeenCalledWith(
    expect.stringMatching(new RegExp(`/o/${birch.id}/banking$`)),
  );
  openURL.mockRestore();
}, 30_000);

test("T08: a failed load shows the error with Try again", async () => {
  await open(
    "/banking",
    http.get(apiUrl("/api/v1/o/:org/bank-accounts"), () =>
      HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 503 }),
    ),
  );
  expect(await screen.findByRole("button", { name: "Try again" }, { timeout: 8000 })).toBeTruthy();
}, 30_000);

test("T09: transactions page by page (infinite scroll) with filters sent to the register", async () => {
  const log: URLSearchParams[] = [];
  const app = await open("/banking/bank-chq", registerEndpoint(120, log));
  const list = await screen.findByTestId("transactions-list", {}, { timeout: 5000 });
  await screen.findByTestId("transaction-e1:1", {}, { timeout: 5000 });
  expect(screen.getByTestId("transactions-count")).toHaveTextContent("120 transactions");
  expect(log[0]?.get("order")).toBe("newest");
  expect(log[0]?.get("limit")).toBe("50");
  expect(log[0]?.get("offset")).toBe("0");
  expect(screen.getByTestId("transaction-unreconciled-e1:1")).toHaveTextContent("Unreconciled");

  // Reaching the end loads the next page, then the last one.
  await fireEvent(list, "onEndReached");
  await waitFor(() => expect(log.some((p) => p.get("offset") === "50")).toBe(true), {
    timeout: 5000,
  });
  await waitFor(
    async () => {
      if (!log.some((p) => p.get("offset") === "100")) {
        await fireEvent(screen.getByTestId("transactions-list"), "onEndReached");
      }
      expect(log.some((p) => p.get("offset") === "100")).toBe(true);
    },
    { timeout: 8000 },
  );
  await waitFor(() => expect(screen.queryByTestId("transactions-more")).toBeNull(), {
    timeout: 5000,
  });
  const pages = log.length;
  await fireEvent(screen.getByTestId("transactions-list"), "onEndReached");
  expect(log.length).toBe(pages); // no next_offset: nothing more is asked

  // Filters: money out, unreconciled only, last 30 days.
  await fireEvent.press(screen.getByRole("tab", { name: /Money out/ }));
  await waitFor(() => expect(log.at(-1)?.get("direction")).toBe("out"), { timeout: 5000 });
  await fireEvent.press(screen.getByTestId("filter-unreconciled"));
  await waitFor(() => expect(log.at(-1)?.get("reconciled")).toBe("false"), { timeout: 5000 });
  await fireEvent.press(screen.getByRole("tab", { name: /Last 30 days/ }));
  await waitFor(() => expect(log.at(-1)?.get("date_from")).toBeTruthy(), { timeout: 5000 });
  expect(log.at(-1)?.get("date_to")).toBeTruthy();

  // A spend money line opens its transaction.
  await fireEvent.press(await screen.findByTestId("transaction-e1:1", {}, { timeout: 5000 }));
  await waitFor(() => expect(app.getPathname()).toBe("/bank-transactions/t1"), { timeout: 5000 });
}, 60_000);

test("T09: transaction detail with lines, totals and the below-zero reason", async () => {
  await open(
    "/bank-transactions/t1",
    http.get(apiUrl("/api/v1/o/:org/bank-transactions/:id"), () =>
      HttpResponse.json({
        id: "t1",
        kind: "spend",
        bank_account: { id: "bank-petty", name: "Petty Cash" },
        date: "2026-12-10",
        contact: { id: "ct", name: "Staples Canada" },
        reference: "INV-77",
        tax_mode: "inclusive",
        subtotal: "100.00",
        tax_total: "13.00",
        total: "113.00",
        status: "posted",
        voided_at: null,
        journal: { id: "j1", number: "J-0042" },
        override: { reason: "Owner paid from pocket", by: "Sam Patel" },
        lines: [
          {
            line: 1,
            account: { id: "acc", code: "6100" },
            description: "Paper",
            amount: "113.00",
            net: "100.00",
            tax_amount: "13.00",
            tax_code: "HST-ON-P",
            taxes: [],
          },
        ],
      }),
    ),
  );
  const detail = await screen.findByTestId("transaction-detail", {}, { timeout: 5000 });
  expect(within(detail).getByText("Spend money")).toBeTruthy();
  expect(within(detail).getByText("Posted")).toBeTruthy();
  expect(within(detail).getByText("-$113.00")).toBeTruthy();
  expect(within(detail).getByText("J-0042")).toBeTruthy();
  expect(within(detail).getByText("HST-ON-P: tax $13.00")).toBeTruthy();
  expect(
    within(screen.getByTestId("transaction-override")).getByText(/Owner paid from pocket/),
  ).toBeTruthy();
}, 30_000);

test("T09: preset ranges in the organisation's calendar", () => {
  expect(rangeDates("30d", "2026-12-16")).toEqual({ from: "2026-11-17", to: "2026-12-16" });
  expect(rangeDates("year", "2026-12-16")).toEqual({ from: "2026-01-01", to: "2026-12-16" });
  expect(rangeDates("all", "2026-12-16")).toEqual({ from: null, to: null });
});

// Y-02-T05 / Y-02-T06: the owner Home cards through the real routes (RNTL + MSW).
// gap-04: an empty organisation shows $0.00 and no "—" / "k"; gap-05: one card failing (server
// `error` state, or its retry failing) leaves the others alone and its "Try again" reloads that
// card only; gated → GatedCard; pull to refresh; "Updated" time; the chart's accessible summary
// and tap-to-detail (en-CA and fr-CA).
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { addDays, todayIn } from "@/format";
import { barHeight, monthName } from "@/features/home";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import {
  EMPTY_SECTIONS,
  failed,
  gated,
  homeEndpoint,
  needsYouEndpoint,
  ok,
  SECTIONS,
  type Sections,
} from "@/test/fixtures/home";

const birch = organisation();

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
});

async function openHome(
  sections: Sections | (() => Sections),
  log: string[] = [],
  retry?: (name: string) => unknown,
) {
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    homeEndpoint(birch.id, sections, log, retry),
    needsYouEndpoint(),
  );
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/home" });
  await screen.findByTestId("bank-card", {}, { timeout: 5000 });
  return app;
}

function withTaxDueIn(days: number): Sections {
  const tax = SECTIONS.tax_due.data;
  return {
    ...SECTIONS,
    tax_due: ok({
      ...tax,
      next_due: { ...tax.next_due, due_date: addDays(todayIn("America/Toronto"), days) },
    }),
  };
}

test("every card, in order: bank balances first, then needs-you, money, owed, bills, tax, loans, SKU", async () => {
  await openHome(withTaxDueIn(12));
  const ids = [
    "bank-card",
    "needs-you-card",
    "money-card",
    "invoices-owed-card",
    "bills-to-pay-card",
    "tax-due-card",
    "loans-card",
    "sku-card",
  ];
  for (const id of ids) expect(screen.getByTestId(id)).toBeTruthy();
  const home = screen.getByTestId("owner-home");
  const order = within(home)
    .getAllByTestId(/-card$/)
    .map((node) => node.props.testID as string);
  expect(order).toEqual(ids);

  expect(within(screen.getByTestId("invoices-owed-card")).getByText("$4,520.00")).toBeTruthy();
  expect(within(screen.getByTestId("invoices-owed-card")).getByText("1 overdue")).toBeTruthy();
  expect(within(screen.getByTestId("bills-to-pay-card")).getByText("Nothing overdue")).toBeTruthy();
  expect(screen.getByTestId("tax-due-countdown")).toHaveTextContent("Due in 12 days");
  expect(within(screen.getByTestId("tax-due-card")).getByText("$3,200.00")).toBeTruthy();
  expect(within(screen.getByTestId("loans-card")).getByText("Truck loan")).toBeTruthy();
  expect(
    within(screen.getByTestId("loans-card")).getByText("1 payment due this week"),
  ).toBeTruthy();
  expect(within(screen.getByTestId("sku-card")).getByText("1. Synthetic oil")).toBeTruthy();
  expect(within(screen.getByTestId("sku-card")).getByText("2 items low on stock")).toBeTruthy();
  expect(
    within(screen.getByTestId("needs-you-card")).getByText("You’re all caught up"),
  ).toBeTruthy();
  expect(screen.getByTestId("home-updated").props.children).toMatch(/^Updated \d/);
}, 30_000);

test("gap-04: an empty organisation shows $0.00 everywhere, never a dash or k", async () => {
  await openHome(EMPTY_SECTIONS);
  const home = screen.getByTestId("owner-home");
  const texts = within(home)
    .queryAllByText(/./)
    .map((node) => String(node.props.children));
  expect(texts.some((t) => /—|\dk\b|\$\d+k/i.test(t))).toBe(false);
  expect(within(screen.getByTestId("bank-card")).getByText("$0.00")).toBeTruthy();
  expect(within(screen.getByTestId("money-card")).getAllByText("$0.00").length).toBe(2);
  expect(
    within(screen.getByTestId("invoices-owed-card")).getAllByText("$0.00").length,
  ).toBeGreaterThan(0);
  expect(within(screen.getByTestId("tax-due-card")).getByText("$0.00")).toBeTruthy();
  expect(within(screen.getByTestId("tax-due-card")).getByText("No tax payment due")).toBeTruthy();
  // Loans / SKU highlights with nothing to show are left out (not an empty card).
  expect(screen.queryByTestId("loans-card")).toBeNull();
  expect(screen.queryByTestId("sku-card")).toBeNull();
  // The chart has empty bars and still reads the months.
  expect(screen.getByTestId("money-month-2026-10").props.accessibilityLabel).toBe(
    "October: in $0.00, out $0.00",
  );
}, 30_000);

test("gap-05: one card fails, the others render; its Try again reloads that card only", async () => {
  const log: string[] = [];
  let retryFails = true;
  await openHome({ ...SECTIONS, tax_due: failed() }, log, (name) => {
    if (name !== "tax_due") return undefined;
    if (retryFails) {
      return HttpResponse.json(
        { detail: "The server had a problem.", code: "server_error" },
        { status: 500, headers: { "X-Request-ID": "mob-7f3a" } },
      );
    }
    return SECTIONS.tax_due;
  });
  // The failing card shows its error with a retry; every other card is there.
  const card = screen.getByTestId("tax-due-card-error");
  expect(within(card).getByText("This card couldn’t be loaded. Try again.")).toBeTruthy();
  expect(screen.getByTestId("bank-card")).toBeTruthy();
  expect(screen.getByTestId("money-card")).toBeTruthy();
  expect(screen.getByTestId("loans-card")).toBeTruthy();

  // Retry fails (5xx): still only that card, now with the server's reference.
  await fireEvent.press(within(card).getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(log).toContain("tax_due"), { timeout: 5000 });
  expect(
    await screen.findByText("Ref: mob-7f3a", { exact: false }, { timeout: 5000 }),
  ).toBeTruthy();
  expect(screen.getByTestId("bank-card")).toBeTruthy();

  // Retry works: the card comes back; the Home itself was not reloaded.
  retryFails = false;
  await fireEvent.press(
    within(screen.getByTestId("tax-due-card-error")).getByRole("button", { name: "Try again" }),
  );
  expect(await screen.findByTestId("tax-due-card", {}, { timeout: 5000 })).toBeTruthy();
  expect(log.filter((s) => s.includes(","))).toHaveLength(1);
  expect(log.filter((s) => s === "tax_due").length).toBeGreaterThanOrEqual(2);
}, 30_000);

test("gated loans card names the product; pull to refresh reloads the Home", async () => {
  const log: string[] = [];
  await openHome({ ...SECTIONS, loans: gated("Finance") }, log);
  const card = screen.getByTestId("loans-card-gated");
  expect(within(card).getByText("Included in Finance")).toBeTruthy();
  expect(screen.queryByTestId("loans-card")).toBeNull();

  const scroll = screen.getByTestId("owner-home");
  await act(async () => {
    scroll.props.refreshControl.props.onRefresh();
  });
  await waitFor(() => expect(log.filter((s) => s.includes(",")).length).toBe(2), {
    timeout: 5000,
  });
}, 30_000);

test("T06: each month reads its summary; a tap shows the month's detail", async () => {
  await openHome(SECTIONS);
  const october = screen.getByTestId("money-month-2026-10");
  expect(october.props.accessibilityLabel).toBe("October: in $12,400.00, out $9,100.00");
  expect(october.props.accessibilityRole).toBe("button");
  expect(screen.getByTestId("money-summary").props.accessibilityLabel).toBe(
    "Last 6 months: in $53,500.00, out $46,700.00",
  );
  await fireEvent.press(october);
  const detail = screen.getByTestId("money-detail");
  expect(within(detail).getByText("October 2026")).toBeTruthy();
  expect(within(detail).getByText("$12,400.00")).toBeTruthy();
  expect(within(detail).getByText("$9,100.00")).toBeTruthy();
  expect(within(detail).getByText("$3,300.00")).toBeTruthy();
  expect(screen.getByTestId("money-month-2026-10").props.accessibilityState).toEqual({
    selected: true,
  });
  // Tap again: the detail closes.
  await fireEvent.press(screen.getByTestId("money-month-2026-10"));
  expect(screen.queryByTestId("money-detail")).toBeNull();
}, 30_000);

test("T06: month names and amounts in French; bars scale to the largest month", () => {
  expect(monthName("2026-10", "fr-CA")).toBe("octobre");
  expect(monthName("2026-10", "en-CA", "short")).toBe("Oct");
  expect(barHeight("12400.00", 1_240_000)).toBe(120);
  expect(barHeight("0.00", 1_240_000)).toBe(0);
  expect(barHeight("1.00", 1_240_000)).toBe(2); // never invisible
  expect(barHeight("5.00", 0)).toBe(0);
});

test("a server error for the whole Home shows the error with retry", async () => {
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    http.get(apiUrl("/api/v1/mobile/home"), () =>
      HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 }),
    ),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: "/home" });
  expect(
    await screen.findByText("Not found in this organisation", {}, { timeout: 5000 }),
  ).toBeTruthy();
  expect(screen.queryByTestId("bank-card")).toBeNull();
}, 30_000);

import { OVERVIEW_COMPONENT_ID } from "@numo9/ui";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { ORG, serveJson } from "../invoices/fixtures";
import { SalesOverviewScreen } from "./SalesOverviewScreen";

/**
 * D-09-T07 — the sales overview on the shared OverviewPage (gap-22: the purchases overview's
 * component); tiles open the invoices list on the same tab; money coming in, customers owing the
 * most and quotes by status; one failing card keeps the others and recovers (gap-05); an empty
 * organisation is told how to start.
 */
const TILES = [
  { key: "draft", label: "Draft", count: 2, amount: "339.00", href: "" },
  { key: "awaiting_approval", label: "Awaiting approval", count: 1, amount: "565.00", href: "" },
  { key: "awaiting_payment", label: "Awaiting payment", count: 5, amount: "4825.00", href: "" },
  { key: "overdue", label: "Overdue", count: 3, amount: "2678.00", href: "" },
];
const AGING = [
  { key: "current", label: "Current", count: 2, amount: "2147.00" },
  { key: "1_30", label: "1–30 days", count: 1, amount: "452.00" },
  { key: "31_60", label: "31–60 days", count: 1, amount: "2000.00" },
  { key: "61_90", label: "61–90 days", count: 0, amount: "0.00" },
  { key: "over_90", label: "Over 90 days", count: 1, amount: "226.00" },
];
const CUSTOMERS = [
  { id: "c1", name: "ON Customer Ltd", owed: "3582.00", overdue: "2452.00", invoices: 3 },
  { id: "c2", name: "Second Ontario Ltd", owed: "1243.00", overdue: "226.00", invoices: 2 },
];
const QUOTES = [
  { key: "draft", label: "Draft", count: 1, amount: "113.00" },
  { key: "sent", label: "Sent", count: 2, amount: "452.00" },
  { key: "accepted", label: "Accepted", count: 0, amount: "0.00" },
];

function serve({ failAging = 0, quotes = 200 } = {}) {
  let failures = failAging;
  const fetcher = vi.fn(
    serveJson((url) => {
      const section = new URL(url, "http://x").searchParams.get("section");
      if (section === "tiles") return { body: { as_of: "2026-09-30", tiles: TILES } };
      if (section === "aging") {
        if (failures > 0) {
          failures -= 1;
          return { status: 500, body: { detail: "boom" } };
        }
        return { body: { as_of: "2026-09-30", aging: AGING } };
      }
      if (section === "quotes")
        return quotes === 200
          ? { body: { as_of: "2026-09-30", quotes: QUOTES } }
          : { status: quotes, body: { code: "entitlement.feature_not_in_package" } };
      return { body: { as_of: "2026-09-30", top_customers: CUSTOMERS } };
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

afterEach(() => vi.unstubAllGlobals());

describe("SalesOverviewScreen (D-09-T07)", () => {
  it("is the shared OverviewPage, kind sales (gap-22)", async () => {
    serve();
    const { container } = renderWithIntl(<SalesOverviewScreen org={ORG} />);
    await screen.findByRole("link", { name: /Overdue: 3 invoices/ });
    const root = container.querySelector(`[data-component=${OVERVIEW_COMPONENT_ID}]`);
    expect(root).toHaveAttribute("data-overview", "sales");
    expect(screen.getByRole("heading", { level: 1, name: "Sales overview" })).toBeVisible();
  });

  it("tiles show count and amount and open the invoices list on the same tab", async () => {
    serve();
    renderWithIntl(<SalesOverviewScreen org={ORG} />);
    const overdue = await screen.findByRole("link", { name: "Overdue: 3 invoices, $2,678.00" });
    expect(overdue).toHaveAttribute("href", `/o/${ORG}/sales/invoices?tab=overdue`);
    expect(screen.getByRole("link", { name: "Draft: 2 invoices, $339.00" })).toHaveAttribute(
      "href",
      `/o/${ORG}/sales/invoices?tab=draft`,
    );
    expect(screen.getByText("Overdue means due before 30 Sep 2026.")).toBeInTheDocument();
  });

  it("shows money coming in, the customers owing the most and quotes by status", async () => {
    serve();
    renderWithIntl(<SalesOverviewScreen org={ORG} />);
    expect(
      await screen.findByRole("img", { name: "Money coming in by age: $4,825.00 owed" }),
    ).toBeInTheDocument();
    const top = screen.getByRole("region", { name: "Customers owing the most" });
    await within(top).findByRole("link", { name: "ON Customer Ltd" });
    expect(top).toHaveTextContent("$2,452.00 overdue");
    expect(top).toHaveTextContent("3 open invoices");
    const quotes = screen.getByRole("region", { name: "Quotes" });
    await within(quotes).findByText("2 quotes");
    expect(quotes).toHaveTextContent("Sent");
    expect(quotes).not.toHaveTextContent("Accepted"); // statuses with no quote are left out
  });

  it("a failing card keeps the others and recovers on Try again (gap-05)", async () => {
    serve({ failAging: 1 });
    renderWithIntl(<SalesOverviewScreen org={ORG} />);
    const card = await screen.findByRole("region", { name: "Money coming in" });
    const alert = await within(card).findByRole("alert");
    expect(alert).toHaveTextContent("Money coming in couldn't be loaded");
    expect(alert).toHaveTextContent(/Reference: web-/);
    expect(await screen.findByRole("link", { name: /Overdue: 3 invoices/ })).toBeVisible();
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("img", { name: "Money coming in by age: $4,825.00 owed" }),
    ).toBeInTheDocument();
    expect(within(card).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("leaves the quotes card out when the package has no quotes", async () => {
    serve({ quotes: 402 });
    renderWithIntl(<SalesOverviewScreen org={ORG} />);
    await screen.findByRole("link", { name: "ON Customer Ltd" });
    await waitFor(() => expect(screen.queryByRole("region", { name: "Quotes" })).toBeNull());
  });

  it("an empty organisation shows zeros and how to start", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          const section = new URL(url, "http://x").searchParams.get("section");
          if (section === "tiles")
            return {
              body: {
                as_of: "2026-09-30",
                tiles: TILES.map((t) => ({ ...t, count: 0, amount: "0.00" })),
              },
            };
          if (section === "aging")
            return { body: { aging: AGING.map((b) => ({ ...b, count: 0, amount: "0.00" })) } };
          if (section === "quotes") return { body: { quotes: [] } };
          return { body: { top_customers: [] } };
        }),
      ),
    );
    renderWithIntl(<SalesOverviewScreen org={ORG} />);
    expect(await screen.findByRole("link", { name: "Overdue: 0 invoices, $0.00" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "No invoices yet" })).toBeVisible();
    expect(await screen.findByText("No customer owes you anything right now.")).toBeVisible();
    expect(screen.getByText("Nothing owed — every approved invoice is paid.")).toBeVisible();
  });

  it("has no axe violations", async () => {
    serve();
    renderWithIntl(<SalesOverviewScreen org={ORG} />);
    await screen.findByRole("link", { name: "ON Customer Ltd" });
    await screen.findByText("2 quotes");
    await waitFor(() => expect(document.querySelector("[aria-busy=true]")).toBeNull());
    await expectNoAxeViolations();
  });
});

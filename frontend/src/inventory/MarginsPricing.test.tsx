import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { MarginsPricing, marginParams, rowLabel } from "./MarginsPricing";
import { deltaTone, signed } from "./pricingApi";
import { marginRow, margins } from "./pricingFixtures";

/** H-12-T11 — Margins & pricing: pivot with drill, sticky totals, n/a COGS, waterfall chart and
 * its table alternative, formula versions, New scenario, axe. */
const ORG = "acme";
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

function serve(calls: { url: string; init?: RequestInit }[]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push({ url, init });
        if (url.includes("/price-scenarios"))
          return { status: 201, body: { id: "scn-9", lines: [] } };
        if (url.includes("category=cat-chairs"))
          return {
            body: margins({
              group: "sku",
              rows: [marginRow({ key: "i-chair", code: "CH-100", name: "Oak dining chair" })],
            }),
          };
        if (url.includes("group=sku"))
          return {
            body: margins({
              group: "sku",
              rows: [
                marginRow({ key: "i-chair", code: "CH-100", name: "Oak dining chair" }),
                marginRow({ key: "i-dlv", code: "DLV", name: "Local delivery", costed: false,
                  cogs: null }),
              ],
            }),
          }; // prettier-ignore
        return { body: margins() };
      }),
    ),
  );
}

describe("pricing helpers (H-12-T11)", () => {
  it("writes signs and tones of deltas, labels empty groups, builds the query", () => {
    expect(signed("12.50")).toBe("+12.50");
    expect(signed("-3.00")).toBe("−3.00");
    expect(signed("0.00")).toBe("0.00");
    expect(signed(null)).toBe("—");
    expect(deltaTone("-1")).toBe("danger");
    expect(deltaTone("2")).toBe("success");
    expect(deltaTone("0")).toBe("neutral");
    const fm = testFormatMessage();
    expect(rowLabel(marginRow({ key: null }), "category", fm)).toBe("No category");
    expect(rowLabel(marginRow({ key: null }), "location", fm)).toBe("No location");
    expect(rowLabel(marginRow({ key: "i", code: "CH-100", name: "Chair" }), "sku", fm)).toBe(
      "CH-100 Chair",
    );
    expect(
      marginParams({ preset: "custom", from: "2026-10-01", to: "2026-10-31", group: "sku" }),
    ).toEqual({ from: "2026-10-01", to: "2026-10-31", group: "sku" });
  });
});

describe("MarginsPricing (H-12-T11)", () => {
  it("shows the pivot, drills a category, totals, formulas and the waterfall both ways", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<MarginsPricing org={ORG} />);
    const table = await screen.findByTestId("margins-table");
    expect(calls[0]!.url).toContain("/analytics/margins?preset=this_quarter&group=category");
    const chairs = within(table).getByText("Chairs").closest("tr")!;
    expect(within(chairs).getByText("$662.80")).toBeInTheDocument();
    expect(within(chairs).getByText("39.5 %")).toBeInTheDocument();
    expect(within(table).getByText("No category")).toBeInTheDocument();
    expect(screen.getByTestId("totals")).toHaveTextContent("CM $1,600.05 (36.1 %)");
    expect(screen.getByTestId("formulas")).toHaveTextContent(
      "inventory.contribution_margin v1 (Numo9 default)",
    );
    // Drill: Chairs → its SKUs.
    const open = within(chairs).getByRole("button", { name: "Show the items of Chairs" });
    expect(open).toHaveAttribute("aria-expanded", "false");
    await user.click(open);
    expect(await within(table).findByText("CH-100 Oak dining chair")).toBeInTheDocument();
    expect(calls.at(-1)!.url).toContain("group=sku&category=cat-chairs");
    expect(
      within(chairs).getByRole("button", { name: "Hide the items of Chairs" }),
    ).toHaveAttribute("aria-expanded", "true");
    // Waterfall: chart with "−" cost labels, then the table alternative.
    const chart = screen.getByTestId("waterfall");
    expect(within(chart).getByText("− Commissions")).toBeInTheDocument();
    expect(
      within(chart).getByText(/leaves a contribution margin of \$1,600\.05/),
    ).toBeInTheDocument();
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "Table" }));
    const alt = screen.getByTestId("waterfall-table");
    const cogs = within(alt).getByText("− COGS").closest("tr")!;
    expect(within(cogs).getByText("$2,370.00")).toBeInTheDocument();
    expect(within(cogs).getByText("53.5 %")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("groups by SKU with n/a COGS and starts a scenario for the rows shown", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const user = userEvent.setup();
    renderWithIntl(<MarginsPricing org={ORG} />);
    await screen.findByTestId("margins-table");
    await user.click(screen.getByRole("button", { name: "SKU" }));
    const table = await screen.findByTestId("margins-table");
    const delivery = (await within(table).findByText("DLV Local delivery")).closest("tr")!;
    expect(within(delivery).getAllByText("n/a").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "SKU" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "New scenario" }));
    const post = calls.find((c) => c.url.endsWith("/price-scenarios"))!;
    expect(JSON.parse(String(post.init!.body))).toMatchObject({
      items: ["i-chair", "i-dlv"],
      baseline_from: "2026-10-01",
      baseline_to: "2026-12-05",
    });
    expect(push).toHaveBeenCalledWith(`/o/${ORG}/inventory/pricing/scenarios/scn-9`);
  });
});

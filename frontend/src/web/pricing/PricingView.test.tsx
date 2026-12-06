import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";

import messages from "../../../messages/en-CA.json";
import { FeatureMatrix, groupRows } from "./FeatureMatrix";
import { trialHref, yearlySavingPercent } from "./money";
import { PricingView } from "./PricingView";
import { SAMPLE } from "./testCatalogue";

const wrap = (ui: React.ReactNode) =>
  render(
    <NextIntlClientProvider locale="en-CA" messages={messages}>
      {ui}
    </NextIntlClientProvider>,
  );

describe("PricingView (Q-01-T11)", () => {
  it("package cards with monthly prices before GST/HST; the toggle switches to yearly", async () => {
    const user = userEvent.setup();
    wrap(
      <PricingView
        packages={SAMPLE.packages}
        founding={SAMPLE.founding}
        locale="en-CA"
        trialBase="/en/start/trial"
      />,
    );
    const cards = screen.getAllByTestId("package-card");
    expect(cards.map((c) => c.dataset.package)).toEqual(["starter", "growth", "complete"]);
    const growth = cards[1]!;
    expect(within(growth).getByTestId("package-price")).toHaveTextContent("$59.00");
    expect(within(growth).getByText("per month")).toBeInTheDocument();
    expect(within(growth).getByText("Founding offer")).toBeInTheDocument();
    expect(within(cards[0]!).queryByText("Founding offer")).toBeNull();
    expect(screen.getByText("Prices in Canadian dollars, before GST/HST.")).toBeInTheDocument();
    expect(
      within(growth).getByRole("link", { name: "Start free trial with Growth (sample)" }),
    ).toHaveAttribute("href", "/en/start/trial?package=growth&interval=month");
    expect(
      within(growth).getByRole("link", { name: "Subscribe now to Growth (sample)" }),
    ).toHaveAttribute("href", "/en/start/trial?package=growth&interval=month&intent=subscribe");
    await user.click(screen.getByRole("radio", { name: "Yearly" }));
    expect(within(growth).getByTestId("package-price")).toHaveTextContent("$590.00");
    expect(within(growth).getByText("Save 16% with yearly billing")).toBeInTheDocument();
    expect(within(growth).getByRole("link", { name: /Subscribe now/ })).toHaveAttribute(
      "href",
      "/en/start/trial?package=growth&interval=year&intent=subscribe",
    );
  });

  it("lists products, free sets and the user limit from the catalogue", () => {
    wrap(
      <PricingView
        packages={SAMPLE.packages}
        founding={SAMPLE.founding}
        locale="en-CA"
        trialBase="/en/start/trial"
      />,
    );
    const complete = screen.getAllByTestId("package-card")[2]!;
    for (const name of ["Accounting", "Tax", "Payroll", "Inventory", "Finance"]) {
      expect(within(complete).getByText(name)).toBeInTheDocument();
    }
    expect(within(complete).getByText("Unlimited users")).toBeInTheDocument();
    expect(
      within(screen.getAllByTestId("package-card")[1]!).getByText("Up to 10 users"),
    ).toBeInTheDocument();
    expect(within(complete).getByText(/free in every package/)).toBeInTheDocument();
  });

  it("phones get a sticky selector with a jump link per package", () => {
    wrap(
      <PricingView
        packages={SAMPLE.packages}
        founding={SAMPLE.founding}
        locale="en-CA"
        trialBase="/t"
      />,
    );
    const nav = screen.getByRole("navigation", { name: "Packages" });
    expect(
      within(nav)
        .getAllByRole("link")
        .map((a) => a.getAttribute("href")),
    ).toEqual(["#package-starter", "#package-growth", "#package-complete"]);
  });

  it("no founding badge once the offer is complete; empty catalogue message", () => {
    const { unmount } = wrap(
      <PricingView
        packages={SAMPLE.packages}
        founding={{ ...SAMPLE.founding, remaining: 0, complete: true }}
        locale="en-CA"
        trialBase="/t"
      />,
    );
    expect(screen.queryByText("Founding offer")).toBeNull();
    unmount();
    wrap(<PricingView packages={[]} founding={SAMPLE.founding} locale="en-CA" trialBase="/t" />);
    expect(screen.getByText(/Packages are being finalised/)).toBeInTheDocument();
  });

  it("helpers: yearly saving and trial links", () => {
    expect(yearlySavingPercent(SAMPLE.packages[1]!)).toBe(16);
    expect(trialHref("/fr/start/trial", "growth", "year")).toBe(
      "/fr/start/trial?package=growth&interval=year",
    );
  });
});

describe("FeatureMatrix (Q-01-T11, gap-61)", () => {
  it("renders exactly the in-app matrix: every feature key once, marks = its packages", () => {
    wrap(<FeatureMatrix matrix={SAMPLE.feature_matrix} />);
    const rows = document.querySelectorAll("tr[data-feature]");
    expect(rows).toHaveLength(SAMPLE.feature_matrix.features.length);
    const packages = SAMPLE.feature_matrix.packages.map((p) => p.code);
    for (const row of SAMPLE.feature_matrix.features) {
      const tr = document.querySelector(`tr[data-feature="${row.key}"]`)!;
      const marks = Array.from(tr.querySelectorAll("td")).map((td) => td.dataset.included);
      expect(marks).toEqual(packages.map((code) => (row.packages.includes(code) ? "yes" : "no")));
    }
  });

  it("groups by product; the first group is open, the others expand on demand", async () => {
    const user = userEvent.setup();
    wrap(<FeatureMatrix matrix={SAMPLE.feature_matrix} />);
    const groups = groupRows(SAMPLE.feature_matrix);
    expect(groups.map((g) => g.code).slice(0, 5)).toEqual([
      "accounting",
      "tax",
      "payroll",
      "inventory",
      "finance",
    ]);
    const accounting = screen.getByRole("button", { name: /Accounting/ });
    const payroll = screen.getByRole("button", { name: /Payroll/ });
    expect(accounting).toHaveAttribute("aria-expanded", "true");
    expect(payroll).toHaveAttribute("aria-expanded", "false");
    const firstPayrollRow = document.querySelector('tbody[data-group="payroll"] tr[data-feature]')!;
    expect(firstPayrollRow).not.toBeVisible();
    await user.click(payroll);
    expect(payroll).toHaveAttribute("aria-expanded", "true");
    expect(firstPayrollRow).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Open all" }));
    expect(screen.getAllByRole("button", { expanded: true }).length).toBe(groups.length);
    expect(screen.getAllByText("Included in Growth (sample)").length).toBeGreaterThan(0);
  });
});

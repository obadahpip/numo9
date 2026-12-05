import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { scenario, scenarioLine } from "./pricingFixtures";
import { deltaWords, lineChanges, ScenarioEditor } from "./ScenarioEditor";
import { ScenarioList } from "./ScenarioList";

/** H-12-T12 — scenario editor: side by side with signed deltas (and words), guard-rail warnings,
 * elasticity explainer, rounding, change on selected lines, per-line edits and expected units,
 * sticky totals with the disclaimer, read-only once applied; the scenarios list; axe. */
const ORG = "acme";

function serve(
  calls: { url: string; init?: RequestInit }[],
  over: Parameters<typeof scenario>[0] = {},
) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push({ url, init });
        if (url.endsWith("/price-scenarios")) return { body: { results: [scenario(over)] } };
        if (init?.method === "PATCH")
          return { body: scenario({ ...over, name: "Winter markdown v2" }) };
        if (url.endsWith("/project")) return { body: scenario(over) };
        return { body: scenario(over) };
      }),
    ),
  );
}

describe("scenario helpers (H-12-T12)", () => {
  it("words deltas and keeps only edited lines", () => {
    const fm = testFormatMessage();
    expect(deltaWords("-12.01", fm)).toBe("down 12.01");
    expect(deltaWords("+3", fm)).toBe("up 3");
    expect(deltaWords("0.00", fm)).toBe("unchanged");
    expect(lineChanges(scenario(), { "i-lamp": { change_value: "60" } })).toEqual([
      { item: "i-lamp", change_value: "60" },
    ]);
  });
});

describe("ScenarioEditor (H-12-T12)", () => {
  it("shows the lines side by side with deltas, warnings, totals and the disclaimer", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<ScenarioEditor org={ORG} id="scn-1" />);
    const table = await screen.findByTestId("scenario-lines");
    expect(screen.getByText("Estimate")).toBeInTheDocument();
    expect(screen.getByTestId("context")).toHaveTextContent(
      "Baseline 2026-10-01 – 2026-10-31 · current prices from Retail (CAD) · created by hand",
    );
    const chair = table.querySelector("tr[data-line='CH-100']") as HTMLElement;
    expect(within(chair).getByText("$107.99")).toBeInTheDocument();
    expect(within(chair).getByText("−$12.01")).toBeInTheDocument();
    expect(within(chair).getAllByText("down 12.01").length).toBe(1);
    expect(within(chair).getByText("$662.80 → $567.92")).toBeInTheDocument();
    expect(within(chair).getByText("No warnings")).toBeInTheDocument();
    const lamp = table.querySelector("tr[data-line='LMP-30']") as HTMLElement;
    expect(
      within(lamp).getByText("Below landed cost: 64.99 is under the unit cost 66.40."),
    ).toBeInTheDocument();
    expect(screen.getByTestId("scenario-totals")).toHaveTextContent(
      "CM $1,225.80 → $1,212.92 (−12.88, -1.1 %) · 1 warning",
    );
    expect(screen.getByTestId("disclaimer")).toHaveTextContent("They are not forecasts");
    await expectNoAxeViolations(container);
    // Elasticity explainer.
    await user.click(screen.getByRole("button", { name: "What is elasticity?" }));
    expect(await screen.findByRole("dialog", { name: "Elasticity" })).toHaveTextContent(
      "−1.5 means a 10 % price cut sells about 15 % more units",
    );
    await user.keyboard("{Escape}");
  });

  it("sets a change on the selected lines and saves line edits", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const user = userEvent.setup();
    renderWithIntl(<ScenarioEditor org={ORG} id="scn-1" />);
    await screen.findByTestId("scenario-lines");
    await user.click(screen.getByRole("checkbox", { name: "Select LMP-30 Brass floor lamp" }));
    const value = screen.getByRole("textbox", { name: "Value" });
    await user.clear(value);
    await user.type(value, "5");
    const elasticity = screen.getByRole("textbox", { name: "Elasticity" });
    await user.clear(elasticity);
    await user.type(elasticity, "-1");
    await user.click(screen.getByRole("button", { name: "Set on 1 line" }));
    const set = calls.find((c) => c.init?.method === "PATCH")!;
    expect(JSON.parse(String(set.init!.body))).toEqual({
      set: {
        change_type: "pct",
        change_value: "5",
        elasticity: "-1",
        rounding: "none",
        items: ["i-lamp"],
      },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved and projected again.");
    const line = screen.getByRole("textbox", { name: "Change value for CH-100 Oak dining chair" });
    await user.clear(line);
    await user.type(line, "-15");
    await user.click(screen.getByRole("button", { name: "Save and project" }));
    const saved = calls.filter((c) => c.init?.method === "PATCH").at(-1)!;
    expect(JSON.parse(String(saved.init!.body))).toEqual({
      lines: [{ item: "i-chair", change_value: "-15" }],
    });
  });

  it("asks expected units for an item without sales and is read-only once applied", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    const noSales = scenarioLine({
      item: { id: "i-set", code: "SET-5", name: "Oak dining set", status: "archived" },
      baseline: { units: "0", revenue: "0.00", cogs: "0.00", variable_costs: "0.00", cm: "0.00" },
      warnings: [{ code: "no_baseline", severity: "warning", params: {},
        message: "No sales in the baseline period: enter expected units to project this item." }],
    }); // prettier-ignore
    serve(calls, { lines: [noSales] });
    renderWithIntl(<ScenarioEditor org={ORG} id="scn-1" />);
    expect(
      await screen.findByRole("textbox", { name: "Expected units for SET-5 Oak dining set" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Archived")).toBeInTheDocument();
    vi.unstubAllGlobals();
    serve(calls, {
      status: "applied",
      applied: { price_list: { id: "pl", name: "Retail" }, from: "2027-01-04", at: null },
    });
    renderWithIntl(<ScenarioEditor org={ORG} id="scn-2" />);
    expect(await screen.findByTestId("read-only")).toHaveTextContent(
      "Applied to Retail from 2027-01-04. The scenario can no longer change.",
    );
  });
});

describe("ScenarioList (H-12-T12)", () => {
  it("lists scenarios with status, estimate and Δ CM, each opening its editor", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const { container } = renderWithIntl(<ScenarioList org={ORG} />);
    const table = await screen.findByTestId("scenario-list");
    const link = within(table).getByRole("link", { name: "Winter markdown" });
    expect(link).toHaveAttribute("href", `/o/${ORG}/inventory/pricing/scenarios/scn-1`);
    expect(within(table).getByText("−$12.88")).toBeInTheDocument();
    expect(within(table).getByText("Estimate")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});

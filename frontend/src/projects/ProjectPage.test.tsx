import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ORG, RENO, costLines, novemberPnl, reno } from "./fixtures";
import { ProjectPage } from "./ProjectPage";

/**
 * J-01-T09 — project page: Budget · Actual · Remaining · Margin %, budget vs actual for the range,
 * and every figure drills to its lines (the panel total equals the figure; each line links to its
 * source document); status change; tasks.
 */
function serve(calls: { url: string; init?: RequestInit }[] = []) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push({ url, init });
        if (url.includes("/pnl")) return { body: novemberPnl };
        if (url.includes("/lines")) {
          return url.includes("kind=revenue")
            ? { body: { ...costLines, kind: "revenue", total: "3750.00", count: 0, lines: [] } }
            : { body: costLines };
        }
        if (url.includes("/tasks")) return { status: 201, body: { id: "t2", name: "Tiling" } };
        if (init?.method === "PATCH") {
          return { body: reno({ status: "completed", status_label: "Completed" }) };
        }
        return { body: reno() };
      }),
    ),
  );
  return calls;
}

const RANGE = { from: "2026-11-01", to: "2026-11-30" };

describe("ProjectPage (J-01-T09)", () => {
  it("shows the header figures and budget vs actual", async () => {
    serve();
    const { container } = renderWithIntl(<ProjectPage org={ORG} id={RENO} initialRange={RANGE} />);
    expect(
      await screen.findByRole("heading", { name: "RENO-24 · Kitchen renovation" }),
    ).toBeVisible();
    const header = container.querySelector("[data-header-figures]") as HTMLElement;
    for (const text of ["Budget", "Actual", "Remaining", "Margin %"]) {
      expect(within(header).getByText(text)).toBeInTheDocument();
    }
    expect(within(header).getByText("$18,400.00")).toBeInTheDocument();
    await waitFor(() => expect(within(header).getByText("$12,525.00")).toBeInTheDocument());
    expect(within(header).getByText("70.0 %")).toBeInTheDocument();
    const table = container.querySelector("[data-budget-vs-actual]") as HTMLElement;
    expect(within(table).getByRole("button", { name: /Revenue: \$3,750.00/ })).toBeVisible();
    expect(within(table).getByText(/\$2,550.00/)).toBeInTheDocument();
    expect(screen.getByText(/Time at cost arrives with timesheets/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("every figure drills to its lines; the panel total equals the figure", async () => {
    const calls = serve();
    renderWithIntl(<ProjectPage org={ORG} id={RENO} initialRange={RANGE} />);
    const figure = await screen.findByRole("button", { name: /Direct costs: \$1,200.00/ });
    await userEvent.click(figure);
    const panel = await screen.findByRole("region", {
      name: /Direct costs · \$1,200.00 · 3 lines/,
    });
    expect(
      calls.some((c) => c.url.includes("kind=cost") && c.url.includes("from=2026-11-01")),
    ).toBe(true);
    const links = within(panel).getAllByRole("link");
    expect(links[0]).toHaveAttribute("href", "/o/x/purchases/bills/b1");
    expect(links).toHaveLength(3);
    await userEvent.click(screen.getByRole("button", { name: /Revenue: \$3,750.00/ }));
    expect(await screen.findByText("No lines in this range.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Costs: \$1,275.00/ }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/lines?kind=cost"))).toBe(true));
  });

  it("changes the status and adds a task", async () => {
    const calls = serve();
    renderWithIntl(<ProjectPage org={ORG} id={RENO} initialRange={RANGE} />);
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Status" }),
      "completed",
    );
    expect(await screen.findByText("Status changed to Completed.")).toBeInTheDocument();
    expect(screen.getByText(/doesn't take new costs or time/)).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Task" }), "Tiling");
    await userEvent.click(screen.getByRole("button", { name: "Add task" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.endsWith("/tasks") && c.init?.method === "POST")).toBe(true),
    );
  });
});

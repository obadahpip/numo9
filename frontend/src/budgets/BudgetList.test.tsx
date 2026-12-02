import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { BudgetList } from "./BudgetList";
import { BUDGET_ID, ORG, budget } from "./fixtures";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

/** K-04-T06 — budgets list: status as a word, version and book, total; create opens the grid. */
describe("BudgetList (K-04-T06)", () => {
  it("lists budgets and creates one", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          urls.push(url);
          if (init?.method === "POST") return { status: 201, body: budget({ id: "new-id" }) };
          return {
            body: {
              results: [
                budget(),
                budget({
                  id: "b2",
                  name: "FY2026 revised",
                  version: "revised",
                  status: "approved",
                  status_label: "Approved",
                }),
              ],
              count: 2,
            },
          };
        }),
      ),
    );
    const user = userEvent.setup();
    const { container } = renderWithIntl(<BudgetList org={ORG} />);
    const link = await screen.findByRole("link", { name: "FY2026 operating" });
    expect(link).toHaveAttribute("href", `/o/${ORG}/accounting/budgets/${BUDGET_ID}`);
    expect(screen.getByText("Approved")).toBeInTheDocument();
    expect(screen.getByText("Revised")).toBeInTheDocument();
    expect(screen.getAllByText("$164,602.00")).toHaveLength(2);
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("checkbox", { name: "Show archived" }));
    await waitFor(() =>
      expect(urls.some((u) => u.includes("status=draft%2Capproved%2Carchived"))).toBe(true),
    );
    await user.click(screen.getByRole("button", { name: "New budget" }));
    await user.type(screen.getByRole("textbox", { name: "Name" }), "FY2027 plan");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith(`/o/${ORG}/accounting/budgets/new-id`));
  });

  it("explains the empty list", async () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: { results: [], count: 0 } }))));
    renderWithIntl(<BudgetList org={ORG} />);
    expect(await screen.findByText("No budgets yet")).toBeInTheDocument();
  });
});

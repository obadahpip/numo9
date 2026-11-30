import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ORG, deck, fit, reno } from "./fixtures";
import { ProjectList, VIEW_KEY } from "./ProjectList";

/**
 * J-01-T09 — projects list: cards or table (remembered), status chips with counts, search, the
 * margin health colour always printed with the percentage and a word; a card opens the project.
 */
function serve(urls: string[] = []) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        const rows = url.includes("q=fit") ? [fit] : [reno(), fit, deck];
        return {
          body: {
            results: rows,
            count: rows.length,
            counts: { active: 3, on_hold: 0, completed: 1, archived: 2 },
          },
        };
      }),
    ),
  );
  return urls;
}

beforeEach(() => window.localStorage.clear());

describe("ProjectList (J-01-T09)", () => {
  it("shows cards with the margin health; the table view is remembered", async () => {
    serve();
    const { container } = renderWithIntl(<ProjectList org={ORG} />);
    const card = await screen.findByRole("link", { name: /RENO-24/ });
    expect(card).toHaveAttribute("href", `/o/${ORG}/projects/${reno().id}`);
    const health = (text: string, root: HTMLElement = document.body) =>
      within(root).getByText(text).closest("[data-health]")?.getAttribute("data-health");
    expect(health("70.0 % · On target", card)).toBe("good");
    expect(health("20.0 % · Below target")).toBe("warning");
    expect(health("-6.2 % · Losing money")).toBe("danger");
    expect(screen.getByText("Internal project")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Active 3" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expectNoAxeViolations(container);
    await userEvent.click(screen.getByRole("button", { name: "Table" }));
    expect(window.localStorage.getItem(VIEW_KEY)).toBe("table");
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Margin" })).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "FIT-07" })).toBeInTheDocument();
  });

  it("filters by status and search", async () => {
    const urls = serve();
    renderWithIntl(<ProjectList org={ORG} />);
    await screen.findByRole("link", { name: /RENO-24/ });
    await userEvent.click(screen.getByRole("button", { name: "Completed 1" }));
    await waitFor(() => expect(urls.some((u) => u.includes("status=completed"))).toBe(true));
    await userEvent.type(screen.getByRole("searchbox", { name: /Search code/ }), "fit");
    await waitFor(() => expect(screen.queryByRole("link", { name: /RENO-24/ })).toBeNull());
  });

  it("explains the empty list", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson(() => ({
          body: {
            results: [],
            count: 0,
            counts: { active: 0, on_hold: 0, completed: 0, archived: 0 },
          },
        })),
      ),
    );
    renderWithIntl(<ProjectList org={ORG} />);
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });
});

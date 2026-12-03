import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { ORG, listAnswer, workbookBody } from "./fixtures";
import { SheetsList } from "./SheetsList";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

/** L-01-T14 — sheets list: search by name, filters by period, tag and template origin; create. */
describe("SheetsList (L-01-T14)", () => {
  it("search finds by name; filters by period, tag and template", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          urls.push(url);
          return { body: listAnswer(url) };
        }),
      ),
    );
    const user = userEvent.setup();
    const { container } = renderWithIntl(<SheetsList org={ORG} />);
    expect(
      await screen.findByRole("link", { name: "Lead schedule — Dec 2026" }),
    ).toBeInTheDocument();
    expect(screen.getByText("3 sheets")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "CCA continuity" })).toBeInTheDocument();
    expect(screen.getAllByText("Blank sheet").length).toBeGreaterThan(0);
    await expectNoAxeViolations(container);
    await user.type(screen.getByRole("searchbox", { name: "Search by name" }), "bank");
    expect(await screen.findByText("1 sheet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Bank lead — RBC chequing" })).toBeInTheDocument();
    expect(urls.some((u) => u.includes("q=bank"))).toBe(true);
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Tag" }), "Tax");
    await waitFor(() => expect(screen.getByText("1 sheet")).toBeInTheDocument());
    expect(screen.getByRole("link", { name: "CCA continuity 2026" })).toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: "Tag" }), "");
    await user.selectOptions(screen.getByRole("combobox", { name: "From template" }), "blank");
    await waitFor(() => expect(screen.getByText("2 sheets")).toBeInTheDocument());
    await user.selectOptions(screen.getByRole("combobox", { name: "From template" }), "");
    await user.type(screen.getByLabelText("Period"), "2026-11");
    await waitFor(() => expect(urls.some((u) => u.includes("period=2026-11"))).toBe(true));
  });

  it("creates a sheet and opens it; explains an empty list", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((_url, init) =>
          init?.method === "POST"
            ? { status: 201, body: workbookBody({ id: "new-id" }) }
            : { body: { results: [], count: 0, tags: [], templates: [] } },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithIntl(<SheetsList org={ORG} />);
    expect(await screen.findByText("No sheets yet")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "New sheet" })[0]!);
    await user.type(screen.getByRole("textbox", { name: "Name" }), "Lead schedule — Jan 2027");
    await user.type(screen.getByRole("textbox", { name: "Tags" }), "Month-end, Bank");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith(`/o/${ORG}/accounting/sheets/new-id`));
  });
});

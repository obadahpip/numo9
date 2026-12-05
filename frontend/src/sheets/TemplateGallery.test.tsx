import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { FakeSheetsServer, NEW_WORKBOOK_ID, ORG } from "./fixtures";
import { TemplateGallery } from "./TemplateGallery";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));

function serve(server: FakeSheetsServer) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/csrf"))
        return new Response(JSON.stringify({ csrfToken: "t" }));
      const answer = server.handle(
        init?.method ?? "GET",
        url,
        init?.body ? JSON.parse(String(init.body)) : undefined,
      );
      return new Response(JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}
afterEach(() => {
  vi.unstubAllGlobals();
  push.mockReset();
});

/** L-03-T08 — the template gallery: scope chips, search, new sheet for a period and book. */
describe("TemplateGallery", () => {
  it("filters by scope and name, then creates a sheet for the chosen month and book", async () => {
    const server = new FakeSheetsServer();
    serve(server);
    const user = userEvent.setup();
    const { container } = renderWithIntl(
      <TemplateGallery org={ORG} today={new Date(2026, 11, 5)} />,
    );
    const chips = await screen.findByRole("group", { name: "Show templates" });
    expect(
      within(chips)
        .getAllByRole("button")
        .map((b) => b.textContent),
    ).toEqual(["All 4", "Built-in 2", "Practice 1", "This organisation 1"]);
    await user.click(within(chips).getByRole("button", { name: "Practice 1" }));
    expect(screen.getByRole("button", { name: /Year-end accruals/ })).toHaveTextContent(
      "North Star CPA · v4",
    );
    expect(screen.queryByRole("button", { name: /Lead schedule/ })).toBeNull();
    await user.click(within(chips).getByRole("button", { name: "All 4" }));
    await user.type(screen.getByRole("searchbox", { name: "Search templates" }), "bank");
    await user.click(screen.getByRole("button", { name: /Bank reconciliation/ }));

    const panel = screen.getByRole("complementary", { name: "Bank reconciliation" });
    expect(within(panel).getByLabelText("From")).toHaveValue("2026-11-01");
    expect(within(panel).getByLabelText("To")).toHaveValue("2026-11-30");
    await user.click(within(panel).getByRole("radio", { name: "Tax book" }));
    await expectNoAxeViolations(container);
    await user.click(within(panel).getByRole("button", { name: "Create sheet" }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith(`/o/${ORG}/accounting/sheets/${NEW_WORKBOOK_ID}`),
    );
    expect(server.instantiated).toEqual([
      {
        version: "7e000000-0000-4000-8000-000000000102",
        body: { period_start: "2026-11-01", period_end: "2026-11-30", book: "tax" },
      },
    ]);
  });

  it("refuses a period that ends before it starts", async () => {
    serve(new FakeSheetsServer());
    const user = userEvent.setup();
    renderWithIntl(<TemplateGallery org={ORG} today={new Date(2026, 11, 5)} />);
    await user.click(await screen.findByRole("button", { name: /Lead schedule/ }));
    const panel = screen.getByRole("complementary", { name: "Lead schedule" });
    const from = within(panel).getByLabelText("From");
    await user.clear(from);
    await user.type(from, "2027-01-01");
    expect(within(panel).getByRole("button", { name: "Create sheet" })).toBeDisabled();
    expect(panel).toHaveTextContent("the first can't be after the last");
  });
});

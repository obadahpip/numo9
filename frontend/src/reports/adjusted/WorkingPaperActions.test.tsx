import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { TB } from "./fixtures";
import { WorkingPaperActions } from "./WorkingPaperActions";

/**
 * K-10-T08 — Export (PDF, XLSX, CSV of reports/adjusted-trial-balance for the screen's period and
 * book) and Send to working paper: disabled with "coming soon" until L-03 registers its target;
 * with a target, the template picker and the created working paper's link.
 */
const PARAMS = { date_from: "2026-01-01", date_to: "2026-12-31", book: "tax" as const };

afterEach(() => vi.unstubAllGlobals());

it("export links download the screen's run", () => {
  renderWithIntl(<WorkingPaperActions org="acme" body={{ ...TB, book: "tax" }} params={PARAMS} />);
  const links = Array.from(document.querySelectorAll("[data-export]")).map((a) =>
    a.getAttribute("href"),
  );
  expect(links).toEqual(
    ["pdf", "xlsx", "csv"].map(
      (file) =>
        `/api/v1/o/acme/reports/adjusted-trial-balance/export?date_from=2026-01-01&date_to=2026-12-31&book=tax&file=${file}`,
    ),
  );
});

it("Send to working paper waits for L-03", () => {
  renderWithIntl(<WorkingPaperActions org="acme" body={TB} params={PARAMS} />);
  const button = screen.getByRole("button", { name: "Send to working paper" });
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription("Working paper templates are coming soon.");
});

it("with a target: pick the template, create, open the working paper", async () => {
  const sent: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "POST") {
          sent.push(JSON.parse(String(init.body)));
          return {
            status: 201,
            body: { id: "wp1", name: "Adjusted TB — 2026", url: "/o/acme/accounting/sheets/wp1" },
          };
        }
        return {
          body: { available: true, templates: [{ key: "lead", name: "Adjusted TB lead sheet" }] },
        };
      }),
    ),
  );
  renderWithIntl(
    <WorkingPaperActions
      org="acme"
      body={{ ...TB, working_paper: { available: true } }}
      params={PARAMS}
    />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Send to working paper" }));
  const dialog = await screen.findByRole("dialog", { name: "Send to working paper" });
  await waitFor(() =>
    expect(within(dialog).getByRole("combobox", { name: "Template" })).toHaveTextContent(
      "Adjusted TB lead sheet",
    ),
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Create working paper" }));
  expect(
    await within(dialog).findByRole("link", { name: "Open Adjusted TB — 2026" }),
  ).toHaveAttribute("href", "/o/acme/accounting/sheets/wp1");
  expect(sent).toEqual([{ ...PARAMS, template: "lead" }]);
});

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { ContinuityReport } from "./ContinuityReport";
import { CONTINUITY, ORG } from "./fixtures";

/**
 * I-02-T13 — the continuity report: cost and accumulated roll-forward by asset type with the
 * assets on expand, the totals row, the GL strip (✓ when tied, ✕ and the reconciliation link
 * otherwise), the dates sent to the API and the K-01 export links for the same dates.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(body: unknown = CONTINUITY) {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        calls.push(url);
        return { body };
      }),
    ),
  );
  return calls;
}

it("rolls cost and accumulated forward by type, ties to the GL and exports the same dates", async () => {
  const user = userEvent.setup();
  const calls = serve();
  const { container } = renderWithIntl(<ContinuityReport org={ORG} />);
  const table = await screen.findByTestId("continuity");
  const total = screen.getByTestId("continuity-total");
  for (const value of ["$18,000.00", "$950.00", "$17,050.00", "$550.00"]) {
    expect(total).toHaveTextContent(value);
  }
  expect(screen.getByTestId("continuity-gl")).toHaveTextContent(
    "GL at 30 Nov 2026: cost $18,000.00 ✓ · accumulated $950.00 ✓",
  );
  expect(within(table).queryByText("FA-0001 Reception desk")).not.toBeInTheDocument();
  await user.click(
    within(table).getByRole("button", { name: "Show the assets of Furniture and fixtures" }),
  );
  expect(within(table).getByText("FA-0001 Reception desk")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "PDF" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/fixed-asset-continuity/export?date_from=2026-01-01&date_to=2026-11-30&file=pdf`,
  );
  expect(screen.getByRole("link", { name: "XLSX" })).toHaveAttribute(
    "href",
    expect.stringContaining("file=xlsx"),
  );
  await expectNoAxeViolations(container);
  await user.clear(screen.getByLabelText("From"));
  await user.type(screen.getByLabelText("From"), "2026-07-01");
  await user.click(screen.getByRole("button", { name: "Update" }));
  expect(calls.at(-1)?.searchParams.get("from")).toBe("2026-07-01");
  expect(calls.at(-1)?.searchParams.get("to")).toBe("2026-11-30");
});

it("shows the difference and the reconciliation link when the GL differs", async () => {
  serve({ ...CONTINUITY, ties: false, gl_cost: "8000.00" });
  renderWithIntl(<ContinuityReport org={ORG} />);
  const strip = await screen.findByTestId("continuity-gl");
  expect(strip).toHaveTextContent("✕ GL at 30 Nov 2026: cost $8,000.00");
  expect(within(strip).getByRole("link", { name: "Show what differs" })).toBeInTheDocument();
});

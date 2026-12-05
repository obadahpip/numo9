import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { ExportDialog } from "./ExportDialog";
import { ORG, YEAR_END, blockedPreview, preview } from "./fixtures";

/**
 * G-07-T10 — the export dialog: the tie-out summary before download (tax-book TB = export, the
 * 2599 = 3640 check, net income, TB totals, Schedule 141), downloads enabled only when ready,
 * the blocker list otherwise, a new year end reloads.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(body: unknown = preview()) {
  const urls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        urls.push(url);
        return { body };
      }),
    ),
  );
  return urls;
}

it("shows the tie-out summary before download and links the files", async () => {
  const user = userEvent.setup();
  const urls = serve();
  renderWithIntl(<ExportDialog org={ORG} yearEnd={YEAR_END} />);
  await user.click(screen.getByRole("button", { name: "Export for T2…" }));
  const dialog = await screen.findByRole("dialog", { name: "Export GIFI for the T2" });
  expect(await within(dialog).findByTestId("gifi-tie-out-verdict")).toHaveTextContent(
    "Tax-book TB = export",
  );
  const assets = within(dialog).getByTestId("gifi-tie-assets");
  expect(assets).toHaveTextContent("Total assets (2599)");
  expect(assets).toHaveTextContent("$128,300.25");
  expect(assets).toHaveTextContent("$0.00");
  expect(within(dialog).getByTestId("gifi-balance-check")).toHaveTextContent(
    "Total assets (2599) $128,300.25 = total liabilities and equity (3640) $128,300.25",
  );
  expect(within(dialog).getByText("Net income after taxes (9999): $29,800.26")).toBeVisible();
  expect(within(dialog).getByText("Defaults from North Star CPA: not saved yet.")).toBeVisible();
  const csv = within(dialog).getByRole("link", { name: "Download CSV" });
  expect(csv).toHaveAttribute("href", `/api/v1/o/${ORG}/tax/gifi/export/csv?year_end=2026-12-31`);
  expect(within(dialog).getByRole("link", { name: "Download GIFI file (.gfi)" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/tax/gifi/export/gfi?year_end=2026-12-31`,
  );
  expect(
    urls.some((u) => u.pathname.endsWith("/export") && u.search === "?year_end=2026-12-31"),
  ).toBe(true);
  await expectNoAxeViolations(dialog);
});

it("lists blockers and disables the downloads while blocked", async () => {
  const user = userEvent.setup();
  serve(blockedPreview());
  renderWithIntl(<ExportDialog org={ORG} yearEnd={YEAR_END} />);
  await user.click(screen.getByRole("button", { name: "Export for T2…" }));
  const blockers = await screen.findByTestId("gifi-blockers");
  expect(within(blockers).getByText("6995 Meals – team lunches — $40.00")).toBeVisible();
  expect(screen.getByRole("button", { name: "Download CSV" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Download GIFI file (.gfi)" })).toBeDisabled();
  expect(screen.queryByRole("link", { name: "Download CSV" })).toBeNull();
});

it("reloads for another year end", async () => {
  const user = userEvent.setup();
  const urls = serve();
  renderWithIntl(<ExportDialog org={ORG} yearEnd={YEAR_END} />);
  await user.click(screen.getByRole("button", { name: "Export for T2…" }));
  await screen.findByTestId("gifi-tie-out");
  const input = screen.getByLabelText("Tax year end");
  await user.clear(input);
  await user.type(input, "2025-12-31");
  await screen.findByTestId("gifi-tie-out");
  expect(urls.some((u) => u.search === "?year_end=2025-12-31")).toBe(true);
});

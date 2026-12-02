import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { AssetRegister } from "./AssetRegister";
import {
  COMPUTERS,
  OUT_OF_BALANCE,
  ORG,
  TYPES,
  assetPage,
  assetRow,
  overview,
  reconciliation,
  serveJson,
} from "./fixtures";

/**
 * I-01-T16 — the asset register: the reconciliation strip (0.00 on the fixture; red with the
 * offending line when out of balance), tabs with counts equal to their lists, type filter and
 * search on the server, the first-run empty state with its three actions (no setup step), error
 * with retry and the locked panel on a 402.
 */
afterEach(() => vi.unstubAllGlobals());

interface Answers {
  list?: (url: URL) => { status?: number; body: unknown };
  overview?: unknown;
  recon?: unknown;
}

function serve(answers: Answers = {}) {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        if (url.pathname.endsWith("/views")) return { body: [] };
        if (url.pathname.endsWith("/assets/overview"))
          return { body: answers.overview ?? overview() };
        if (url.pathname.endsWith("/assets/reconciliation"))
          return { body: answers.recon ?? reconciliation() };
        if (url.pathname.endsWith("/asset-types")) return { body: { results: TYPES } };
        calls.push(url);
        if (answers.list) return answers.list(url);
        const status = url.searchParams.get("status");
        const rows = assetPage().results.filter((r) => !status || r.status === status);
        return { body: { ...assetPage(rows), count: rows.length } };
      }),
    ),
  );
  return calls;
}

it("lists assets with the strip at 0.00, tabs whose counts equal their lists", async () => {
  serve();
  renderWithIntl(<AssetRegister org={ORG} />);
  expect(await screen.findByText("Reception desk")).toBeInTheDocument();
  const strip = await screen.findByRole("region", { name: "Register and general ledger" });
  expect(
    await within(strip).findByText("Register $48,200.00 · GL $48,200.00 · Difference $0.00"),
  ).toBeInTheDocument();
  expect(within(strip).getByText("Ties to the ledger")).toBeInTheDocument();
  expect(screen.getByText("Register starts on 1 Apr 2026, your conversion date.")).toBeVisible();
  const grid = screen.getByRole("grid", { name: "Fixed assets" });
  expect(within(grid).getByText("$10,000.00")).toBeInTheDocument();
  expect(within(grid).getByText("Class 8")).toBeInTheDocument();
  expect(within(grid).getByText("Bill BILL-0007")).toBeInTheDocument();
  const tabs = screen.getByRole("tablist", { name: "Asset status" });
  expect(within(tabs).getByRole("tab", { name: "All (2)" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await userEvent.click(within(tabs).getByRole("tab", { name: "Draft (1)" }));
  await waitFor(() => expect(within(grid).queryByText("Reception desk")).toBeNull());
  expect(within(grid).getAllByRole("row").length - 1).toBe(1); // one data row = Draft (1)
  await expectNoAxeViolations();
});

it("filters by type and searches on the server", async () => {
  const calls = serve();
  renderWithIntl(<AssetRegister org={ORG} />);
  await screen.findByText("Reception desk");
  await userEvent.selectOptions(await screen.findByLabelText("Type"), COMPUTERS);
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("asset_type")).toBe(COMPUTERS));
  await userEvent.type(
    screen.getByPlaceholderText("Search number, name, serial or location"),
    "desk",
  );
  await waitFor(() => expect(calls.at(-1)?.searchParams.get("q")).toBe("desk"), {
    timeout: 2000,
  });
});

it("turns the strip red with the offending journal line when out of balance", async () => {
  serve({ recon: OUT_OF_BALANCE });
  renderWithIntl(<AssetRegister org={ORG} />);
  const strip = await screen.findByRole("region", { name: "Register and general ledger" });
  expect(await within(strip).findByText("Out of balance")).toBeInTheDocument();
  expect(within(strip).getByText(/Difference -\$750\.00/)).toBeInTheDocument();
  await userEvent.click(within(strip).getByRole("button", { name: "Show what's different" }));
  expect(within(strip).getByText(/Shelving, not registered/)).toBeInTheDocument();
});

it("opens a fresh organisation on the first-run state with three actions — no setup", async () => {
  serve({
    overview: overview({ empty: true, start_source: "fiscal_year", start_date: "2026-01-01" }),
    list: () => ({
      body: { ...assetPage([]), status_counts: { draft: 0, registered: 0, disposed: 0 } },
    }),
  });
  renderWithIntl(<AssetRegister org={ORG} />);
  expect(await screen.findByText("Your fixed-asset register")).toBeInTheDocument();
  for (const name of ["Add asset", "Import register", "Create from a bill"])
    expect(screen.getAllByRole("link", { name }).length).toBeGreaterThan(0);
  expect(screen.queryByText(/start date/i)).toBeNull();
  expect(
    screen.getByText("Register starts on 1 Jan 2026, the start of your fiscal year."),
  ).toBeVisible();
});

it("shows the locked panel on a 402 and an error with retry", async () => {
  serve({
    list: () => ({
      status: 402,
      body: {
        code: "entitlement.feature_not_in_package",
        feature: "accounting.fixed_assets.read",
        product: "accounting",
        product_name: "Accounting",
        detail: "Accounting isn't in this organisation's package.",
      },
    }),
  });
  const { unmount } = renderWithIntl(<AssetRegister org={ORG} />);
  expect(
    await screen.findByText("Accounting isn't in this organisation's package"),
  ).toBeInTheDocument();
  expect(screen.queryByRole("grid")).toBeNull();
  unmount();
  let fail = true;
  serve({
    list: () => (fail ? { status: 500, body: {} } : { body: assetPage([assetRow()]) }),
  });
  renderWithIntl(<AssetRegister org={ORG} />);
  const retry = await screen.findByRole("button", { name: "Try again" });
  fail = false;
  await userEvent.click(retry);
  expect(await screen.findByText("Reception desk")).toBeInTheDocument();
});

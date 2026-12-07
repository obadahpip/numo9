import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Board } from "./api";
import { MigrationsBoard } from "./MigrationsBoard";

/** T-01-T52 — the practice's migrations board: stage, difference, readiness; chips drill. */
const ROWS: Board["results"] = [
  {
    organisation: { id: "o1", name: "Profitex Accounting" },
    batch: "b1",
    stage: "imported",
    conversion_date: "2026-07-01",
    difference: "0.00",
    rejects: 0,
    readiness: 83,
    milestones: {},
    link: "/o/o1/settings/data/move-to-numo9",
  },
  {
    organisation: { id: "o2", name: "Pilot Client Inc." },
    batch: "b2",
    stage: "draft",
    conversion_date: "2026-07-01",
    difference: null,
    rejects: 0,
    readiness: 17,
    milestones: {},
    link: "/o/o2/settings/data/move-to-numo9",
  },
];
let urls: string[];
beforeEach(() => {
  urls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        const stage = new URL(url, "http://x").searchParams.get("stage") ?? "";
        return {
          body: {
            practice: { id: "p1", name: "North Star CPA" },
            scope: "all",
            scopes: ["mine", "all"],
            stage,
            counts: { all: 2, imported: 1, draft: 1 },
            results: ROWS.filter((r) => !stage || r.stage === stage),
          },
        };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("shows stage, difference and readiness; a stage count drills to its batches", async () => {
  const user = userEvent.setup();
  renderWithIntl(<MigrationsBoard practice="p1" />);
  const table = await screen.findByRole("table");
  const rows = within(table).getAllByRole("row").slice(1);
  expect(
    within(rows[0]!).getByRole("link", { name: "Open Profitex Accounting's import" }),
  ).toHaveAttribute("href", "/o/o1/settings/data/move-to-numo9");
  expect(within(rows[0]!).getByText("Imported")).toBeInTheDocument();
  expect(within(rows[0]!).getByText("0.00")).toBeInTheDocument();
  expect(within(rows[0]!).getAllByText("83%").length).toBeGreaterThan(0);
  await user.click(screen.getByRole("button", { name: "Imported (1)" }));
  expect(urls.at(-1)).toContain("stage=imported");
  expect(await screen.findAllByRole("row")).toHaveLength(2);
});

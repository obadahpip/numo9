import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { MovementCover, reasonText } from "./MovementCover";
import { coverOf, type Movement, type MovementRow } from "./movementCoverApi";

/** H-10-T08 — Movement & cover: traffic-light cover chips with words, class chips and filters,
 * badges, sortable headers with ⓘ explainers, selection → bulk bar (write-down draft dialog,
 * markdown disabled with its reason), row menu, axe. */
const ORG = "acme";
const T = { dead_days: 180, slow_cover_days: 180, fast_cover_days: 30 };

function row(code: string, name: string, over: Partial<MovementRow> = {}): MovementRow {
  return {
    item: { id: `i-${code}`, code, name },
    location: { id: "l-main", code: "MAIN", name: "Main warehouse" },
    on_hand: "10",
    on_hand_value: "50.00",
    back_order: false,
    sold: "12",
    velocity: "0.4000",
    sigma: "1.1626",
    days: 30,
    history_days: 30,
    stockout_days: 0,
    insufficient_history: false,
    cover_days: "25.0",
    last_sale: "2026-10-22",
    last_receipt: "2026-10-28",
    idle_days: 9,
    opening: "12",
    received: "11",
    sell_through: "52.2",
    cogs: "60.00",
    average_value: "22.50",
    turnover: "2.67",
    dio: "11.3",
    class: "fast",
    reason: "fast.cover",
    ...over,
  };
}

const ROWS = [
  row("RUG-8", "Wool rug", {
    on_hand: "9", on_hand_value: "45.00", velocity: "0.0000", sigma: "0.0000", cover_days: null,
    last_sale: "2026-04-01", idle_days: 213, sell_through: "0.0", turnover: "0.00", dio: null,
    class: "dead", reason: "dead.idle",
  }),
  row("DSK-2", "Walnut desk", { on_hand: "70", cover_days: "70.0", class: "normal", reason: "normal" }),
  row("LMP-30", "Brass floor lamp", {
    location: { id: "l-mtl", code: "MTL", name: "Montréal Store" }, on_hand: "6",
    on_hand_value: "30.00", cover_days: "24.0", insufficient_history: true, history_days: 16,
  }),
  row("TB-200", "Oak table", {
    location: { id: "l-mtl", code: "MTL", name: "Montréal Store" }, on_hand: "-2",
    on_hand_value: "0.00", back_order: true, cover_days: "0.0", sell_through: null,
    insufficient_history: true, history_days: 2,
  }),
]; // prettier-ignore

function movement(over: Partial<Movement> = {}): Movement {
  return {
    as_at: "2026-10-31",
    window: 90,
    exclude_stockouts: false,
    period: { from: "2026-08-03", to: "2026-10-31" },
    snapshot: {
      first_date: "2026-08-02",
      last_date: "2026-10-31",
      built_at: "2026-11-01T08:27:00Z",
    },
    thresholds: T,
    counts: { fast: 2, normal: 1, slow: 0, dead: 1, all: 4, insufficient_history: 2 },
    total: 4,
    sort: "cover",
    direction: "desc",
    limit: 50,
    offset: 0,
    markdown_available: false,
    rows: ROWS,
    ...over,
  };
}

function serve(calls: { url: string; init?: RequestInit }[]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push({ url, init });
        if (url.includes("/locations")) return { body: { results: [], counts: {} } };
        if (url.includes("/movement/write-downs"))
          return {
            status: 201,
            body: {
              drafts: [
                {
                  id: "adj-1", status: "draft", href: `/o/${ORG}/inventory/adjustments/adj-1`,
                  location: { id: "l-main", code: "MAIN", name: "Main warehouse" },
                  estimated_value: "45.00", lines: [],
                },
              ],
              skipped: 0,
            },
          }; // prettier-ignore
        if (url.includes("class=dead")) return { body: movement({ rows: [ROWS[0]!], total: 1 }) };
        return { body: movement() };
      }),
    ),
  );
}

describe("coverOf (H-10-T08)", () => {
  it("is green up to Fast, amber up to Slow, red above or without sales, neutral otherwise", () => {
    const base = { on_hand: "10", back_order: false };
    expect(coverOf({ ...base, cover_days: "30.0" }, T)).toEqual({ kind: "days", tone: "success" });
    expect(coverOf({ ...base, cover_days: "30.1" }, T)).toEqual({ kind: "days", tone: "warning" });
    expect(coverOf({ ...base, cover_days: "180.0" }, T).tone).toBe("warning");
    expect(coverOf({ ...base, cover_days: "180.1" }, T).tone).toBe("danger");
    expect(coverOf({ ...base, cover_days: null }, T)).toEqual({ kind: "none", tone: "danger" });
    expect(coverOf({ on_hand: "0", back_order: false, cover_days: "0.0" }, T).kind).toBe("out");
    expect(coverOf({ on_hand: "-2", back_order: true, cover_days: "0.0" }, T).kind).toBe(
      "backorder",
    );
  });

  it("explains the class in words", () => {
    const fm = testFormatMessage();
    expect(reasonText(ROWS[0]!, T, fm)).toBe(
      "No sale for 213 days while stock is on hand (Dead: 180 days or more).",
    );
    expect(reasonText(ROWS[2]!, T, fm)).toBe("Selling with cover of 30 days or less (Fast).");
  });
});

describe("MovementCover (H-10-T08)", () => {
  it("shows the table with chips, badges, filters, explainers and the bulk actions", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    serve(calls);
    const user = userEvent.setup();
    const { container } = renderWithIntl(<MovementCover org={ORG} />);
    const table = await screen.findByTestId("movement-table");
    expect(screen.getByTestId("snapshot")).toHaveTextContent("Stock snapshot as of");
    const rug = within(table).getByText("RUG-8 Wool rug").closest("tr")!;
    expect(within(rug).getByText("No recent sales").closest("[data-cover]")).toHaveAttribute(
      "data-cover",
      "danger",
    );
    expect(within(rug).getByLabelText("Class: Dead")).toBeInTheDocument();
    const desk = within(table).getByText("DSK-2 Walnut desk").closest("tr")!;
    expect(within(desk).getByLabelText("Cover 70 days")).toHaveAttribute("data-cover", "warning");
    const lamp = within(table).getByText("LMP-30 Brass floor lamp").closest("tr")!;
    expect(within(lamp).getByText("New: 16 days of history")).toBeInTheDocument();
    const owed = within(table).getByText("TB-200 Oak table").closest("tr")!;
    expect(within(owed).getByText("Back-order -2").closest("[data-cover]")).toHaveAttribute(
      "data-cover",
      "neutral",
    );
    expect(within(table).getByRole("columnheader", { name: /Cover/ })).toHaveAttribute(
      "aria-sort",
      "descending",
    );
    expect(screen.getByRole("button", { name: "Dead 1" })).toHaveAttribute("aria-pressed", "false");
    expect(calls[0]!.url).toContain("sort=cover&direction=desc&limit=50&offset=0");
    expect(screen.getByRole("link", { name: "Export CSV" }).getAttribute("href")).toMatch(
      /movement\/export\?sort=cover&direction=desc&type=csv$/,
    );
    await expectNoAxeViolations(container);

    // ⓘ explainer.
    await user.click(within(table).getByRole("button", { name: "What is Cover?" }));
    const explainer = await screen.findByRole("dialog", { name: "Days of cover" });
    expect(explainer).toHaveTextContent("Green: 30 days or less · Amber: up to 180");
    await user.keyboard("{Escape}");

    // Sort by velocity, then the class filter re-queries.
    await user.click(within(table).getByRole("button", { name: "Sort by Velocity/day" }));
    expect(calls.at(-1)!.url).toContain("sort=velocity&direction=desc");
    await user.click(screen.getByRole("button", { name: "Dead 1" }));
    expect(calls.at(-1)!.url).toContain("class=dead");
    expect(await within(table).findAllByRole("row")).toHaveLength(2); // header + the rug

    // Select the rug: the bulk bar; markdown disabled with its reason; the write-down dialog.
    await user.click(
      within(table).getByRole("checkbox", { name: "Select RUG-8 Wool rug at MAIN" }),
    );
    const bar = screen.getByRole("region", { name: "Actions on the selected rows" });
    expect(bar).toHaveTextContent("1 selected");
    const markdown = within(bar).getByRole("button", { name: "Create markdown scenario" });
    expect(markdown).toBeDisabled();
    expect(bar).toHaveTextContent("Markdown scenarios arrive with price scenarios");
    await user.click(within(bar).getByRole("button", { name: "Create write-down draft" }));
    const dialog = await screen.findByRole("dialog", {
      name: "Create write-down adjustment draft",
    });
    expect(dialog).toHaveTextContent("MAIN — draft 1");
    expect(within(dialog).getByTestId("write-down-total")).toHaveTextContent("$45.00");
    await user.click(within(dialog).getByRole("button", { name: "Create drafts" }));
    const post = calls.find((c) => c.url.includes("write-downs"))!;
    expect(JSON.parse(String(post.init?.body))).toMatchObject({
      items: [{ item: "i-RUG-8", location: "l-main" }],
    });
    expect(await screen.findByText("1 draft adjustment created (not posted).")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open draft MAIN" })).toHaveAttribute(
      "href",
      `/o/${ORG}/inventory/adjustments/adj-1`,
    );
  });

  it("opens the row menu with the class reason", async () => {
    serve([]);
    const user = userEvent.setup();
    renderWithIntl(<MovementCover org={ORG} />);
    const table = await screen.findByTestId("movement-table");
    await user.click(
      within(table).getByRole("button", { name: "Actions for RUG-8 Wool rug at MAIN" }),
    );
    const menu = within(table).getByRole("menu");
    expect(
      within(menu).getByRole("menuitem", { name: "Create markdown scenario" }),
    ).toHaveAttribute("aria-disabled", "true");
    await user.click(within(menu).getByRole("menuitem", { name: "Why this class?" }));
    const why = await screen.findByRole("dialog", { name: "RUG-8 Wool rug — Dead" });
    expect(why).toHaveTextContent("No sale for 213 days while stock is on hand");
  });

  it("opens the draft price scenario the markdown action created (H-12-T09)", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          calls.push({ url, init });
          if (url.includes("/locations")) return { body: { results: [], counts: {} } };
          if (url.includes("/movement/markdown"))
            return {
              status: 201,
              body: { id: "scn-1", href: `/o/${ORG}/inventory/pricing/scenarios/scn-1`, lines: 1 },
            };
          return { body: movement({ markdown_available: true }) };
        }),
      ),
    );
    const user = userEvent.setup();
    renderWithIntl(<MovementCover org={ORG} />);
    const table = await screen.findByTestId("movement-table");
    await user.click(
      within(table).getByRole("button", { name: "Actions for RUG-8 Wool rug at MAIN" }),
    );
    await user.click(screen.getByRole("menuitem", { name: "Create markdown scenario" }));
    const link = await screen.findByRole("link", { name: /Markdown scenario created/ });
    expect(link).toHaveAttribute("href", `/o/${ORG}/inventory/pricing/scenarios/scn-1`);
    const post = calls.find((c) => c.url.includes("/movement/markdown"))!;
    expect(JSON.parse(String(post.init?.body))).toEqual({
      items: [{ item: "i-RUG-8", location: "l-main" }],
    });
  });
});
